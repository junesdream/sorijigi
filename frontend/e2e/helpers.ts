import { expect, type Page } from "@playwright/test";

import { TEST_EMAIL, TEST_PASSWORD } from "./fake-api";
import { msg, url, type Locale } from "./i18n-helpers";

// Log in through the login page, then land on `path` (the page's `?next=`): the fake API accepts
// any email and any password but WRONG_PASSWORD, and every later call of the page is signed in.
export async function signIn(page: Page, path = "/") {
  await page.goto(`/login?next=${encodeURIComponent(path)}`);
  await page.getByLabel("Email").fill(TEST_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  const [pathname] = path.split(/[?#]/);
  await expect.poll(() => new URL(page.url()).pathname).toBe(pathname);
}

// The same login in another language: the labels come from messages/<locale>/auth.json, and the
// page lands on `route` of that language.
export async function signInAs(page: Page, locale: Locale, route = "/") {
  await page.goto(`${url(locale, "/login")}?next=${encodeURIComponent(route)}`);
  await page.getByLabel(msg(locale, "auth", "login.email"), { exact: true }).fill(TEST_EMAIL);
  await page.getByLabel(msg(locale, "auth", "login.password"), { exact: true }).fill(TEST_PASSWORD);
  await page.getByRole("button", { name: msg(locale, "auth", "login.submit"), exact: true }).click();
  await expect.poll(() => new URL(page.url()).pathname).toBe(url(locale, route.split(/[?#]/)[0]));
}

const MENU_PATHS: Record<string, string> = {
  Home: "/",
  Catalog: "/catalog",
  History: "/history",
  "Policy watcher": "/policies",
  Help: "/help",
};

// Click a menu link and wait until the navigation is done: the URL changed and the link of the
// page that is shown is marked current. Clicking the next link while Next is still committing
// the previous navigation can leave the click waiting for the link to be "stable" (flaky, a
// timeout every few runs), so the next step must start from a settled page.
export async function menu(page: Page, name: string) {
  const link = page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true });
  await link.click();
  const path = MENU_PATHS[name];
  // Polling the URL, not waitForURL: that waits for a "load" event, which a client-side
  // navigation (or the router.replace of a restored catalog) does not always give. The default
  // expect deadline (5 s) is enough on the production build: the slowest of 138 navigations took
  // 0.4 s (the dev server needed up to 16 s, which is why a 30 s deadline was set before).
  await expect
    .poll(() => new URL(page.url()).pathname, { message: `URL after "${name}"` })
    .toMatch(path === "/" ? /^\/$/ : new RegExp(`^${path}`));
  await expect(link).toHaveAttribute("aria-current", "page");
}

// The CSV upload of the catalog page is folded away ("Advanced"): open it if it is closed.
export async function openCsvUpload(page: Page) {
  const advanced = page.getByTestId("catalog-advanced");
  if ((await advanced.getAttribute("open")) === null) {
    await advanced.getByText("Advanced: upload a CSV").click();
  }
  await expect(page.getByTestId("catalog-upload")).toBeVisible();
}

// Visit enough other pages that Next drops the home page from its cache of kept pages (a plain
// "away and back" keeps it, so that alone would not show the bug).
export async function visitOtherPages(page: Page) {
  for (const name of ["History", "Catalog", "Policy watcher", "History", "Catalog", "Policy watcher"]) {
    await menu(page, name);
  }
}

export const audioFile = (buffer: Buffer, name = "tone.wav") => ({
  name, mimeType: "audio/wav", buffer,
});

// Switch the language through the globe menu of the top bar (`name`: the language in its own
// name). The page reloads in that language; Next may keep hidden copies of the old page, so the
// visible menu button is the one to open.
export async function switchLanguage(page: Page, name: "English" | "Deutsch" | "한국어") {
  await page.locator('[data-testid="language-menu"]:visible').click();
  await page.getByRole("menuitem", { name, exact: true }).click();
}
