import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { makeReport } from "./report-fixture";
import { menu, signIn } from "./helpers";

// The browser tab: "<page> · SORIJIGI 소리지기", the home page has the long name, and the tab
// icon is the 소리 seal (app/icon.png, app/apple-icon.png).
const NAME = "SORIJIGI 소리지기";

test("the home page has the long default title, every other page its own short one", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await expect(page).toHaveTitle(`${NAME} – AI music release check`);

  for (const [link, title] of [
    ["Catalog", "Catalog"], ["History", "History"], ["Policy watcher", "Policy watcher"],
    ["Help", "Help"],
  ]) {
    await menu(page, link);
    await expect(page).toHaveTitle(`${title} · ${NAME}`);
  }
  await menu(page, "Home");
  await expect(page).toHaveTitle(`${NAME} – AI music release check`);
});

test("the report page names the track, a check page names the check", async ({ page }) => {
  await setupFakeApi(page, makeReport("allowed"));
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await expect(page.getByTestId("glance")).toBeVisible();
  await expect(page).toHaveTitle(`Report · Midnight Drive · ${NAME}`);

  await page.locator('[data-glance="spotify"] a').click();
  await page.waitForURL(/\/runs\/run1\/checks\/spotify$/);
  await expect(page).toHaveTitle(`Spotify · Report · ${NAME}`);
});

test("the tab icon is the seal: a PNG for the browser and one for the home screen", async ({ page, request }) => {
  await page.goto("/help");
  const icons = await page.locator('link[rel="icon"], link[rel="apple-touch-icon"]').evaluateAll(
    (links) => links.map((link) => [link.getAttribute("rel"), link.getAttribute("href"), link.getAttribute("type")]),
  );
  const png = icons.find(([rel, href]) => rel === "icon" && href?.includes("icon.png"));
  const apple = icons.find(([rel, href]) => rel === "apple-touch-icon" && href?.includes("apple-icon.png"));
  expect(png, "an icon.png link").toBeTruthy();
  expect(apple, "an apple-touch-icon link").toBeTruthy();
  for (const entry of [png, apple]) {
    const response = await request.get(entry![1]!);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("image/png");
    expect((await response.body()).subarray(1, 4).toString()).toBe("PNG");
  }
});
