import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { makeDraftReport, makeReport } from "./report-fixture";
import { reviewCatalog } from "./review-catalog";
import { menu, signIn } from "./helpers";

// One standard container (max-w-6xl = 1152 px, centered, side padding 40 px from 1024 px up); a
// form is 672 px, the intro sentence 800 px. It is checked on a laptop (1280) up to a big monitor
// (2560). On a phone nothing changes: every page is the screen width and does not scroll sideways.
const PAGE = 1152;
const PADDING = 40;
const READABLE = 672;
const INTRO = 800;
const SCREENS = [1280, 1440, 1920, 2560];

const box = async (page: Page, selector: string) => {
  const found = await page.locator(selector).first().boundingBox();
  expect(found, `${selector} is on the page`).not.toBeNull();
  return found!;
};

// A block that is centered: left and right margin are equal (the scrollbar is overlay in the
// test browser, so the page is the viewport wide).
function expectCentered(found: { x: number; width: number }, screen: number) {
  expect(Math.abs(found.x - (screen - found.x - found.width))).toBeLessThanOrEqual(2);
}

async function expectNoSideScroll(page: Page) {
  const [scroll, client] = await page.evaluate(() => [
    document.documentElement.scrollWidth, document.documentElement.clientWidth,
  ]);
  expect(scroll).toBeLessThanOrEqual(client);
}

async function openRun(page: Page) {
  await setupFakeApi(page, makeReport("allowed"));
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await expect(page.getByTestId("glance")).toBeVisible();
}

for (const screen of SCREENS) {
  test.describe(`desktop ${screen} px`, () => {
    test.use({ viewport: { width: screen, height: 1000 } });
    test.beforeEach(({}, info) => {
      test.skip(info.project.name !== "desktop", "a phone has its own check below");
    });

    // The container: at most 1152 px, centered, with a visible margin left and right.
    async function expectContainer(page: Page) {
      const main = await box(page, "main:visible");
      expect(main.width).toBeLessThanOrEqual(PAGE);
      expectCentered(main, screen);
      expect(main.x).toBeGreaterThanOrEqual((screen - PAGE) / 2 - 1);
      expect(main.x).toBeGreaterThanOrEqual(40); // a margin you can see, also at 1280 px
      return main;
    }

    test("home: one centered container, the intro 800 px, the form a column", async ({ page }) => {
      await setupFakeApi(page);
      await signIn(page);
      await expect(page.getByRole("button", { name: "Check track" })).toBeVisible();
      const main = await expectContainer(page);

      // cards and steps start inside the container's padding, not at its edge
      for (const selector of ['[aria-label="Start a check"]', '[aria-label="How it works"]']) {
        const block = await box(page, selector);
        expect(block.x).toBeGreaterThanOrEqual(main.x + PADDING - 1);
        expect(block.x + block.width).toBeLessThanOrEqual(main.x + main.width - PADDING + 1);
      }
      // the four steps are one row
      const steps = await page.locator('[aria-label="How it works"] > li').evaluateAll(
        (items) => items.map((item) => Math.round(item.getBoundingClientRect().y)),
      );
      expect(new Set(steps).size).toBe(1);

      const intro = await box(page, "main:visible > p");
      expect(intro.width).toBeLessThanOrEqual(INTRO);
      expectCentered(intro, screen);
      expect(intro.height).toBeGreaterThan(40); // two lines, not one long one

      const form = await box(page, "form");
      expect(form.width).toBeLessThanOrEqual(READABLE);
      expectCentered(form, screen);
      await expectNoSideScroll(page);
    });

    test("run: progress left, report right, both inside the container", async ({ page }) => {
      await openRun(page);
      const main = await expectContainer(page);
      const track = await box(page, '[data-testid="run-status"] >> xpath=ancestor::main//*[normalize-space()="Track"]');
      const report = await box(page, '[data-testid="report"]');
      expect(track.x + track.width).toBeLessThan(report.x); // side by side
      expect(track.x).toBeGreaterThanOrEqual(main.x + PADDING - 1);
      expect(report.x + report.width).toBeLessThanOrEqual(main.x + main.width - PADDING + 1);
      await expectNoSideScroll(page);
    });

    test("catalog: the album form is a column, the overview uses the container", async ({ page }) => {
      await setupFakeApi(page);
      await signIn(page, "/catalog");
      await expect(page.getByTestId("album-form")).toBeVisible();
      await expectContainer(page);
      const form = await box(page, '[data-testid="album-form"]');
      expect(form.width).toBeLessThanOrEqual(READABLE);
      expectCentered(form, screen);
      await expectNoSideScroll(page);
    });

    test("catalog overview and history sit in the same container", async ({ page }) => {
      const review = reviewCatalog([{ run_id: "r1", title: "One", report: makeDraftReport({}) }], []);
      await setupFakeApi(page, undefined, review);
      await signIn(page, "/catalog?id=cat1");
      await expect(page.getByTestId("catalog-table")).toBeVisible();
      const main = await expectContainer(page);
      const table = await box(page, '[data-testid="catalog-table"]');
      expect(table.x).toBeGreaterThanOrEqual(main.x + PADDING - 1);
      expect(table.x + table.width).toBeLessThanOrEqual(main.x + main.width - PADDING + 1);
      await menu(page, "History");
      await expectContainer(page);
    });

    test("help keeps one readable column", async ({ page }) => {
      await setupFakeApi(page);
      await signIn(page);
      await menu(page, "Help");
      const main = await box(page, "main:visible");
      expect(main.width).toBeLessThanOrEqual(READABLE);
      expectCentered(main, screen);
    });
  });
}

test.describe("phone (390 px)", () => {
  test.beforeEach(({}, info) => {
    test.skip(info.project.name !== "mobile-390", "the desktop checks are above");
  });

  test("home, run and catalog are the screen width and do not scroll sideways", async ({ page }) => {
    await openRun(page);
    expect((await box(page, "main:visible")).width).toBe(390);
    expect((await box(page, '[data-testid="report"]')).width).toBe(390 - 32); // 16 px gutter each side
    await expectNoSideScroll(page);
    // the order is the old one: progress, then the report
    const track = await box(page, '[data-testid="run-status"] >> xpath=ancestor::main//*[normalize-space()="Track"]');
    const report = await box(page, '[data-testid="report"]');
    expect(track.y).toBeLessThan(report.y);

    await menu(page, "Home");
    await expect(page.getByRole("button", { name: "Check track" })).toBeVisible();
    expect((await box(page, "main:visible")).width).toBe(390);
    await expectNoSideScroll(page);

    await menu(page, "Catalog");
    await expect(page.getByTestId("album-form")).toBeVisible();
    expect((await box(page, "main:visible")).width).toBe(390);
    await expectNoSideScroll(page);
  });
});
