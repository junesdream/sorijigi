import { expect, type Page } from "@playwright/test";

// Enter the access code once through the gate (the fake API accepts any code).
export async function signIn(page: Page, path = "/") {
  await page.goto(path);
  await page.locator("#access-code").fill("any-code-123456");
  await page.getByRole("button", { name: "Continue" }).click();
}

const MENU_PATHS: Record<string, string> = {
  Home: "/",
  Catalog: "/catalog",
  History: "/history",
  "Policy watcher": "/policies",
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
  // navigation (or the router.replace of a restored catalog) does not always give. The dev
  // server compiles pages on demand: measured, a navigation takes up to ~16 s on a slow machine,
  // so this is the deadline of the navigation itself (not a pause), not of the whole test.
  await expect
    .poll(() => new URL(page.url()).pathname, { message: `URL after "${name}"`, timeout: 30_000 })
    .toMatch(path === "/" ? /^\/$/ : new RegExp(`^${path}`));
  await expect(link).toHaveAttribute("aria-current", "page", { timeout: 30_000 });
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
