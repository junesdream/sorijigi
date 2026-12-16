import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { makeDraftReport, makeReport } from "./report-fixture";
import { reviewCatalog } from "./review-catalog";
import { signIn } from "./helpers";

// Smallest text on the screen: 14 px for badges, table cells and meta text; helper and
// description sentences are 16 px (text-base), see the readability review of 2026-12-16.
const MIN_PX = 14;
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function smallText(page: Page) {
  return page.evaluate((min) => {
    const found: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent?.trim() ?? "";
      const el = node.parentElement;
      if (!text || !el || !el.checkVisibility() || el.closest("nextjs-portal")) continue;
      const size = parseFloat(getComputedStyle(el).fontSize);
      if (size < min) found.push(`${size}px: ${text.slice(0, 40)}`);
    }
    return found;
  }, MIN_PX);
}

async function expectNoSideScroll(page: Page) {
  const [scroll, client] = await page.evaluate(() => [
    document.documentElement.scrollWidth, document.documentElement.clientWidth,
  ]);
  expect(scroll).toBeLessThanOrEqual(client);
}

const noTool = (report: ReturnType<typeof makeDraftReport>) => ({
  ...report,
  track: { ...report.track, ai_tool: "none" },
  checks: report.checks.filter((c) => c.check !== "license"), // the backend skips that check
});

const license = (page: Page, title: string) =>
  page.getByTestId("catalog-row").filter({ hasText: title }).locator('[data-check="license"]');

test("catalog: a track without an AI tool says so, a track with one never does", async ({ page }) => {
  const review = reviewCatalog([
    { run_id: "r1", title: "With Tool", report: makeDraftReport({}) },
    { run_id: "r2", title: "Without Tool", report: noTool(makeDraftReport({})) },
  ]);
  await setupFakeApi(page, undefined, review);
  await signIn(page, "/catalog?id=cat1");
  await expect(license(page, "With Tool")).toContainText("Allowed");
  await expect(license(page, "Without Tool")).toHaveText("No AI tool");
  await expectNoSideScroll(page);
  expect(await smallText(page)).toEqual([]);
});

test("catalog: Pending only while a track with a tool is not checked yet", async ({ page }) => {
  await setupFakeApi(page); // its catalog has one track with a tool, status "created"
  await signIn(page, "/catalog?id=cat1");
  await expect(license(page, "Draft Song")).toHaveText("Pending");
});

test("catalog: a track without an AI tool says so before it is checked", async ({ page }) => {
  await setupFakeApi(page);
  // registered later, so it answers before the fake API's own catalog
  await page.route(`${API}/catalogs/cat1`, (route) =>
    route.fulfill({
      headers: { "access-control-allow-origin": "*", "access-control-allow-headers": "*" },
      json: {
        catalog_id: "cat1", created_at: "2026-12-05T10:00:00Z", budget_usd: 1, total_cost_usd: 0,
        cost_complete: true,
        tracks: [{
          row: 1, run_id: "run1", title: "Draft Song", artist: "Test Artist",
          target_platforms: ["spotify"], ai_tool: "none", status: "created", total_cost_usd: 0,
          cost_complete: true,
        }],
      },
    }));
  await signIn(page, "/catalog?id=cat1");
  await expect(license(page, "Draft Song")).toHaveText("No AI tool");
});

test("home form and report: no text under 14 px, no sideways scroll", async ({ page }) => {
  await setupFakeApi(page, makeReport("allowed"));
  await signIn(page);
  await page.locator("#access-code").waitFor({ state: "detached" });
  await page.getByRole("button", { name: "Load example" }).click();
  await expect(page.getByRole("button", { name: "Check track" })).toBeVisible();
  expect(await smallText(page)).toEqual([]);
  await expectNoSideScroll(page);

  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await expect(page.getByTestId("glance")).toBeVisible();
  expect(await smallText(page)).toEqual([]);
  await expectNoSideScroll(page);
});
