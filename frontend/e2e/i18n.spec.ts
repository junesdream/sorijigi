import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { LOCALES, msg, url, type Locale } from "./i18n-helpers";
import { makeReport } from "./report-fixture";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const NAV = ["home", "catalog", "history", "policies", "help"] as const;
const NAV_PATHS = { home: "/", catalog: "/catalog", history: "/history", policies: "/policies", help: "/help" };

// The same flow in every language; the texts come from messages/<locale>/*.json (i18n-helpers.ts).
async function signIn(page: Page, locale: Locale, route = "/") {
  await page.goto(url(locale, route));
  await page.locator("#access-code").fill("any-code-123456");
  await page.getByRole("button", { name: msg(locale, "gate", "continue"), exact: true }).click();
}

for (const locale of LOCALES) {
  test.describe(locale, () => {
    test("the page declares its language and the menu is in it", async ({ page }) => {
      await setupFakeApi(page);
      await signIn(page, locale);
      await expect(page.locator("html")).toHaveAttribute("lang", locale);
      const nav = page.getByRole("navigation", { name: msg(locale, "shell", "nav.label"), exact: true });
      for (const item of NAV) {
        await expect(
          nav.getByRole("link", { name: msg(locale, "shell", `nav.${item}`), exact: true }),
        ).toHaveAttribute("href", url(locale, NAV_PATHS[item]));
      }
    });

    test("a menu link stays in the language", async ({ page }) => {
      await setupFakeApi(page);
      await signIn(page, locale);
      const nav = page.getByRole("navigation", { name: msg(locale, "shell", "nav.label"), exact: true });
      await nav.getByRole("link", { name: msg(locale, "shell", "nav.help"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/help")}$`));
      await expect(
        page.getByRole("heading", { name: msg(locale, "help", "title"), exact: true }),
      ).toBeVisible();
      await expect(page.locator("html")).toHaveAttribute("lang", locale);
    });

    test("the form sends the language of the page and opens the run in it", async ({ page }) => {
      const api = await setupFakeApi(page);
      let body: Record<string, unknown> | null = null;
      page.on("request", (request) => {
        if (request.method() === "POST" && new URL(request.url()).pathname === "/runs") {
          body = request.postDataJSON();
        }
      });
      await signIn(page, locale);
      await page.getByRole("button", { name: msg(locale, "trackForm", "actions.loadExample"), exact: true }).click();
      await page.getByRole("button", { name: msg(locale, "trackForm", "actions.check"), exact: true }).click();
      await page.waitForURL(new RegExp(`${url(locale, "/runs/run1")}$`));
      expect(api.runsCreated()).toBe(1);
      expect(body).toMatchObject({ language: locale });
    });

    test("the report shows its labels in the language", async ({ page }) => {
      await setupFakeApi(page, makeReport("not_allowed"));
      await signIn(page, locale);
      await page.getByRole("button", { name: msg(locale, "trackForm", "actions.loadExample"), exact: true }).click();
      await page.getByRole("button", { name: msg(locale, "trackForm", "actions.check"), exact: true }).click();
      await page.waitForURL(new RegExp(`${url(locale, "/runs/run1")}$`));
      const glance = page.getByTestId("glance");
      await expect(glance).toBeVisible();
      // The verdict of a platform tile, written by the labels hook, not by the backend.
      await expect(glance).toContainText(msg(locale, "labels", "verdict.not_allowed"));
      await expect(page.getByTestId("license-banner")).toBeVisible();
      // The fixed disclaimer of the report is not the backend's English sentence.
      await expect(
        page.getByText(msg(locale, "common", "disclaimer"), { exact: true }).first(),
      ).toBeVisible();
    });

    test("a rejected access code is explained in the language", async ({ page }) => {
      await setupFakeApi(page);
      await page.route(`${API}/auth/check`, (route) =>
        route.fulfill({
          status: 401, contentType: "application/json", body: JSON.stringify({ detail: "no" }),
          headers: { "access-control-allow-origin": "*", "access-control-allow-headers": "*" },
        }),
      );
      await signIn(page, locale);
      await expect(page.locator("#access-code")).toBeVisible();
      await expect(page.getByText(msg(locale, "gate", "invalidCode"))).toBeVisible();
    });

    test("an unreachable API is reported in the language", async ({ page }) => {
      await setupFakeApi(page);
      await page.route(`${API}/health`, (route) => route.abort());
      await signIn(page, locale);
      await expect(page.getByTestId("api-unreachable")).toHaveText(msg(locale, "home", "apiStatus.unreachable"));
    });
  });
}

test("the language switch keeps the page and what was typed", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "en");
  await page.locator("#title").fill("Switch Song");
  const switcher = page.getByRole("navigation", { name: msg("en", "shell", "language.label"), exact: true });

  await switcher.getByRole("link", { name: "Deutsch" }).click();
  await expect(page).toHaveURL(/\/de$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await expect(page.locator("#title")).toHaveCount(1);
  await expect(page.locator("#title")).toHaveValue("Switch Song");

  await page.getByRole("navigation", { name: msg("de", "shell", "nav.label"), exact: true })
    .getByRole("link", { name: msg("de", "shell", "nav.help"), exact: true }).click();
  // Next keeps the page it left (hidden) until the new one is shown: wait for the new one.
  await expect(
    page.getByRole("heading", { name: msg("de", "help", "title"), exact: true }),
  ).toBeVisible();
  await page.getByRole("navigation", { name: msg("de", "shell", "language.label"), exact: true })
    .getByRole("link", { name: "한국어" }).click();
  await expect(page).toHaveURL(/\/ko\/help$/);
  await expect(
    page.getByRole("heading", { name: msg("ko", "help", "title"), exact: true }),
  ).toBeVisible();
  await expect(page.locator("#title")).toHaveCount(0); // the help page has no form
  // Back to English: the unprefixed URL is not sent back to Korean by the old cookie, and a
  // reload keeps the choice. The page the draft was typed on has one form, in one language.
  await page.getByRole("navigation", { name: msg("ko", "shell", "language.label"), exact: true })
    .getByRole("link", { name: "English" }).click();
  await expect(page).toHaveURL(/\/help$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("navigation", { name: msg("en", "shell", "nav.label"), exact: true })
    .getByRole("link", { name: msg("en", "shell", "nav.home"), exact: true }).click();
  await expect(page.locator("#title")).toHaveCount(1);
  await expect(page.locator("#title")).toHaveValue("Switch Song");
});

test("an unknown language prefix is a 404, English stays unprefixed", async ({ page }) => {
  const unknown = await page.goto("/fr/help");
  expect(unknown?.status()).toBe(404);
  await page.goto("/help");
  await expect(page).toHaveURL(/\/help$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
});

test("the browser language picks German or Korean on the first visit", async ({ browser }) => {
  for (const [accept, locale] of [["de-DE,de;q=0.9", "de"], ["ko-KR,ko;q=0.9", "ko"]] as const) {
    const context = await browser.newContext({ locale: accept.split(",")[0], extraHTTPHeaders: { "accept-language": accept } });
    const page = await context.newPage();
    await page.goto("/help");
    await expect(page).toHaveURL(new RegExp(`/${locale}/help$`));
    await context.close();
  }
});

test("Korean text uses Noto Sans KR; English and German keep the display fonts", async ({ page }) => {
  await setupFakeApi(page);
  const family = async (locale: Locale) => {
    // A visit remembers the language in a cookie; the unprefixed English URL would follow it.
    await page.context().clearCookies();
    await page.goto(url(locale, "/help"));
    return page.evaluate(() => getComputedStyle(document.body).fontFamily);
  };
  expect(await family("ko")).toMatch(/^"?Noto Sans KR/);
  expect(await family("en")).not.toMatch(/^"?Noto Sans KR/);
  expect(await family("de")).not.toMatch(/^"?Noto Sans KR/);
  // The Hangul glyphs are not drawn from a fallback: the face is requested for this page.
  await page.goto(url("ko", "/help"));
  await page.evaluate(() => document.fonts.ready);
  const loaded = await page.evaluate(() =>
    [...document.fonts].filter((f) => f.family.includes("Noto Sans KR") && f.status === "loaded").length);
  expect(loaded).toBeGreaterThan(0);
});
