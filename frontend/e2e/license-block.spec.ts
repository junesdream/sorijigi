import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { LICENSE_REASON, makeReport } from "./report-fixture";
import { signIn } from "./helpers";

// Open the report of a finished run (the fake API serves `report` for it).
async function openReport(page: import("@playwright/test").Page, license: Parameters<typeof makeReport>[0]) {
  await setupFakeApi(page, makeReport(license));
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await expect(page.getByTestId("glance")).toBeVisible();
}

test("a license that does not allow monetization: red banner above the glance, locks on platforms", async ({ page }) => {
  await openReport(page, "not_allowed");
  const banner = page.getByTestId("license-banner");
  await expect(banner).toContainText("Monetization is blocked by the AI tool license");

  const bannerBox = await banner.boundingBox();
  const glanceBox = await page.getByTestId("glance").boundingBox();
  expect(bannerBox && glanceBox && bannerBox.y + bannerBox.height <= glanceBox.y).toBe(true);

  // platforms show the lock, not their own $ / warning icon; the license tile keeps its answer
  for (const platform of ["spotify", "youtube_channel"]) {
    const icon = page.locator(`[data-glance="${platform}"] [data-monetization]`);
    await expect(icon).toHaveAttribute("data-monetization", "blocked_by_license");
    await expect(icon).toHaveAttribute("title", "Monetization: Blocked by license");
  }
  await expect(page.locator('[data-glance="license"] [data-monetization]')).toHaveAttribute(
    "data-monetization", "not_allowed",
  );

  // "Read why" opens the license page in the same tab, no new login prompt
  await banner.getByRole("link", { name: "Read why" }).click();
  await page.waitForURL(/\/runs\/run1\/checks\/license$/);
  await expect(page.getByRole("heading", { name: "Log in to continue" })).toHaveCount(0);
});

test("the license page gives one reason, not several hints side by side", async ({ page }) => {
  await openReport(page, "not_allowed");
  await page.locator('[data-glance="license"] a').click();
  await page.waitForURL(/\/runs\/run1\/checks\/license$/);

  const reason = page.locator('[data-check="license"]:visible').getByTestId("license-reason");
  await expect(reason).toContainText("Monetization: Not allowed");
  await expect(reason).toContainText(LICENSE_REASON);
  // Next keeps the report page hidden behind this one (its print copy has the same text), so
  // only the check shown now is looked at.
  const card = page.locator('[data-check="license"]:visible');
  await expect(card.getByTestId("monetization-adjusted")).toHaveCount(0);
  // the note is shown once (in the box), not again as a grey line
  await expect(card.getByText(LICENSE_REASON)).toHaveCount(1);
});

test("a license that allows monetization: no banner, platforms keep their own icon", async ({ page }) => {
  await openReport(page, "allowed");
  await expect(page.getByTestId("license-banner")).toHaveCount(0);
  await expect(page.locator('[data-glance="youtube_channel"] [data-monetization]')).toHaveAttribute(
    "data-monetization", "allowed",
  );
  await expect(page.locator('[data-glance="spotify"] [data-monetization]')).toHaveAttribute(
    "data-monetization", "conditional",
  );
  await page.locator('[data-glance="license"] a').click();
  await page.waitForURL(/\/runs\/run1\/checks\/license$/);
  await expect(page.locator('[data-check="license"]:visible').getByTestId("license-reason")).toHaveCount(0);
});

test("\"with conditions\" is the wording everywhere, never \"under conditions\"", async ({ page }) => {
  await openReport(page, "allowed");
  // tile icon, the verdict tile and the check page all say "with conditions"
  await expect(page.locator('[data-glance="spotify"] [data-monetization]')).toHaveAttribute(
    "title", "Monetization: Allowed with conditions",
  );
  await page.locator('[data-glance="spotify"] a').click();
  await page.waitForURL(/\/runs\/run1\/checks\/spotify$/);
  const card = page.locator('[data-check="spotify"]:visible');
  await expect(card).toContainText("Monetization: Allowed with conditions");
  await expect(page.locator("body")).not.toContainText("under conditions");
});

test("the report says what it is based on: the description, not the audio", async ({ page }) => {
  await openReport(page, "allowed");
  await expect(page.getByTestId("report-basis")).toHaveText(
    "Based on your description – the audio itself is not analysed.",
  );
});
