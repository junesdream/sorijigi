import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { menu, signIn } from "./helpers";

test("after Load example a yellow notice says it is example data; Clear form empties the form", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await expect(page.getByTestId("example-notice")).toHaveCount(0);

  await page.getByRole("button", { name: "Load example" }).click();
  const notice = page.getByTestId("example-notice");
  await expect(notice).toContainText("This is example data");
  await expect(page.locator("#title")).toHaveValue("Midnight Drive");
  // yellow, the status colour for "be careful" (a computed oklch value is not worth parsing)
  await expect(notice).toHaveClass(/neon-yellow/);

  // one "Clear form" while the notice is shown (the one in the notice)
  await expect(page.getByRole("button", { name: "Clear form" })).toHaveCount(1);
  await notice.getByRole("button", { name: "Clear form" }).click();
  await expect(notice).toHaveCount(0);
  await expect(page.locator("#title")).toHaveValue("");
  await expect(page.getByRole("button", { name: "Clear form" })).toHaveCount(1); // the normal one is back
});

test("the example notice stays after a reload and is gone once the form was sent", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.reload();
  await expect(page.getByTestId("example-notice")).toBeVisible();

  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await page.goto("/");
  await expect(page.getByTestId("example-notice")).toHaveCount(0);
});

test("the footer shows 소리지기 like the header title, and RainbowDev in rainbow, not bold", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  const footer = page.locator("footer");
  const style = (name: string) =>
    footer.getByText(name, { exact: true }).evaluate((el) => {
      const css = getComputedStyle(el);
      return {
        image: css.backgroundImage, clip: css.backgroundClip, colour: css.color,
        font: css.fontFamily, weight: css.fontWeight,
      };
    });
  // the footer name is the Hangul title of the header: same font, same rainbow
  const title = await page
    .getByRole("heading", { name: "소리지기" })
    .evaluate((el) => {
      const css = getComputedStyle(el);
      return { image: css.backgroundImage, clip: css.backgroundClip, colour: css.color,
        font: css.fontFamily, weight: css.fontWeight };
    });
  const wordmark = await style("소리지기");
  expect(wordmark.font).toBe(title.font);
  expect(wordmark.image).toContain("linear-gradient");
  expect(wordmark.image).toBe(title.image);
  expect(wordmark.clip).toBe("text");
  expect(wordmark.colour).toBe(title.colour);
  expect(wordmark.weight).toBe(title.weight);
  await expect(footer).not.toContainText("SORIJIGI"); // the Latin wordmark is gone from the footer

  // RainbowDev: the same rainbow, but the weight of the text beside it (not bold)
  const author = await style("RainbowDev");
  const plain = await style("Not legal advice");
  expect(author.image).toBe(wordmark.image); // the same gradient
  expect(author.clip).toBe("text");
  expect(author.colour).toBe(wordmark.colour); // transparent: the gradient is the text colour
  expect(author.weight).toBe(plain.weight);
  expect(Number(author.weight)).toBeLessThan(600);
  // still a link to the author's page, opened in a new tab (external)
  await expect(footer.getByRole("link", { name: "RainbowDev" })).toHaveAttribute("target", "_blank");
});

test("the header names the app in two lines, also on a phone", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  // (Next keeps the hidden login page in the DOM too, so only the visible header counts)
  const subtitle = page.locator('[data-testid="header-subtitle"]:visible');
  const lines = subtitle.locator("span");
  await expect(lines).toHaveText([
    "SORIJIGI (keeper of sound)", "AI Music Rights & Release Compliance Agent",
  ]);
  await expect(subtitle).not.toContainText("·"); // no dot between them
  const [first, second] = await lines.evaluateAll(
    (spans) => spans.map((span) => span.getBoundingClientRect().toJSON()),
  );
  expect(second.y).toBeGreaterThanOrEqual(first.y + first.height - 1); // the second is below
  // both lines are inside the screen, and nothing makes the page scroll sideways
  const width = page.viewportSize()!.width;
  for (const line of [first, second]) {
    expect(line.x).toBeGreaterThanOrEqual(0);
    expect(line.x + line.width).toBeLessThanOrEqual(width);
  }
  const [scroll, client] = await page.evaluate(() => [
    document.documentElement.scrollWidth, document.documentElement.clientWidth,
  ]);
  expect(scroll).toBeLessThanOrEqual(client);
  // the same header on another page
  await menu(page, "Help");
  // (Next keeps the hidden home page in the DOM, so only the visible header counts)
  await expect(page.locator('[data-testid="header-subtitle"]:visible span')).toHaveCount(2);
});
