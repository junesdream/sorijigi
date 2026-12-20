import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";

// Screenshots of the header for a review of its layout: not a test, it only runs with
//   SCREENSHOTS=1 SHOTS_TAG=before|after npx playwright test e2e/header-shots.spec.ts
// (both projects: desktop and mobile-390). The pictures go to docs/reviews/<SHOTS_DIR>/, by
// default 2026-12-20-header.
const OUT = path.join(
  process.cwd(), "..", "docs", "reviews", process.env.SHOTS_DIR ?? "2026-12-20-header",
);
const TAG = process.env.SHOTS_TAG ?? "after";
const hideDevToast = "nextjs-portal { display: none !important; }";

// The page polls in the background, so "networkidle" never comes: wait for the header and the
// session (the account area renders only once GET /auth/me answered), then for the fonts.
async function settle(page: Page) {
  await expect(page.locator("header h1:visible").first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(800);
  await page.addStyleTag({ content: hideDevToast });
}

test("header screenshots", async ({ page }, info) => {
  test.skip(!process.env.SCREENSHOTS, "only with SCREENSHOTS=1");
  const name = (state: string) => path.join(OUT, `${TAG}-${state}-${info.project.name}.png`);
  await setupFakeApi(page);

  await page.goto("/");
  await settle(page);
  await page.screenshot({ path: name("signed-out"), fullPage: false });

  await signIn(page, "/");
  await settle(page);
  await page.screenshot({ path: name("signed-in"), fullPage: false });
  if (TAG === "before") return; // the old header had no menus

  for (const menu of ["account-menu", "language-menu"]) {
    await page.locator(`[data-testid="${menu}"]:visible`).click();
    await expect(page.getByRole("menu")).toBeVisible();
    await page.waitForTimeout(300); // the open animation
    await page.screenshot({ path: name(`${menu}-open`), fullPage: false });
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toHaveCount(0); // closed before the next one opens
  }

  // German, signed out: a new page with its own fake API (the fake keeps its session in memory)
  const fresh = await page.context().newPage();
  await setupFakeApi(fresh);
  await fresh.goto("/de/login");
  await settle(fresh);
  await fresh.screenshot({ path: name("signed-out-de"), fullPage: false });
  await fresh.close();
});

test("track form audio screenshot (check mode)", async ({ page }, info) => {
  test.skip(!process.env.SCREENSHOTS, "only with SCREENSHOTS=1");
  await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await signIn(page, "/");
  await settle(page);
  await page.locator("#track-audio").setInputFiles({
    name: "midnight-drive.wav", mimeType: "audio/wav", buffer: Buffer.alloc(44 + 44100),
  });
  const section = page.getByTestId("audio-section");
  await section.scrollIntoViewIfNeeded();
  await section.screenshot({ path: path.join(OUT, `${TAG}-form-audio-${info.project.name}.png`) });
});
