import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";

// The top bar spans the window like in most apps: globe and account at its right end with the
// usual side padding (not in the centered page column), and not glued to the top edge.
async function measure(page: Page) {
  const bar = page.getByTestId("top-bar");
  await expect(bar).toBeVisible();
  const width = page.viewportSize()!.width;
  const box = (await bar.boundingBox())!;
  const globe = (await page.getByTestId("language-menu").boundingBox())!;
  const items = bar.locator("> div > *");
  const last = (await items.last().boundingBox())!;
  return { width, box, globe, last };
}

for (const signedIn of [false, true]) {
  test(`the top bar spans the window, menus at its right end (${signedIn ? "signed in" : "signed out"})`, async ({ page }) => {
    await setupFakeApi(page);
    if (signedIn) await signIn(page, "/");
    else await page.goto("/login");
    if (signedIn) await expect(page.getByTestId("account-menu")).toBeVisible();
    const { width, box, globe, last } = await measure(page);

    expect(box.x).toBe(0);
    expect(box.width).toBe(width); // the whole window, not the 1152 px column
    const gap = width - (last.x + last.width);
    expect(gap).toBeGreaterThanOrEqual(14); // normal padding on the right ...
    expect(gap).toBeLessThanOrEqual(34); // ... and really at the right end
    expect(globe.x).toBeLessThan(last.x); // globe first, account last
    expect(globe.y).toBeGreaterThanOrEqual(8); // not glued to the top edge
    expect(globe.y + globe.height).toBeLessThanOrEqual(box.y + box.height);
    // one row, above the logo
    const title = (await page.locator("header h1:visible").first().boundingBox())!;
    expect(box.y + box.height).toBeLessThanOrEqual(title.y);
    expect(Math.abs(globe.y + globe.height / 2 - (last.y + last.height / 2))).toBeLessThan(3);
  });
}

test("a long address is shortened before the @ and keeps its domain; the menu shows it all", async ({ page }, info) => {
  test.skip(info.project.name === "mobile-390", "the phone shows only the icon");
  const email = "a.very.long.local.part.of.an.address-2026@example.com";
  await setupFakeApi(page);
  await page.goto("/login?next=%2F");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct-horse-battery");
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  const shown = page.getByTestId("account-email");
  await expect(shown).toBeVisible();
  expect((await shown.boundingBox())!.width).toBeLessThanOrEqual(12 * 16 + 1);
  const domain = shown.getByText("@example.com", { exact: true });
  await expect(domain).toBeVisible();
  // the domain is not cut: its text fits its box
  expect(await domain.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.getByTestId("account-menu").click();
  await expect(page.getByRole("menu")).toContainText(email);
});
