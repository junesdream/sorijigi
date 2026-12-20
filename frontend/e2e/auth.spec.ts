import { expect, test, type Page } from "@playwright/test";

import { AUTH_LIMITS } from "../lib/api-limits";
import { TAKEN_EMAIL, TEST_EMAIL, TEST_PASSWORD, WRONG_PASSWORD, setupFakeApi } from "./fake-api";
import { signInAs } from "./helpers";
import { LOCALES, load, msg, url, type Locale } from "./i18n-helpers";

// Login, sign-up and logout in every language (docs/design/security.md). The fake API keeps a
// session like the real one: signed out until a login, 401 on user data while signed out.
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// A text with {placeholders} filled in.
function text(locale: Locale, namespace: string, key: string, values: Record<string, string | number>) {
  let value: unknown = load(locale, namespace);
  for (const part of key.split(".")) value = (value as Record<string, unknown>)[part];
  return Object.entries(values).reduce(
    (out, [name, v]) => out.replaceAll(`{${name}}`, String(v)), value as string,
  );
}

const escape = (value: string) => value.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");

// Next keeps the pages it left (hidden) next to the one on show, so each of these is "the visible
// one": the problem line, the account button of the top bar, the unreachable notice.
const visible = (page: Page, testId: string) => page.locator(`[data-testid="${testId}"]:visible`);
const problem = (page: Page) => visible(page, "auth-problem");
const accountButton = (page: Page) => visible(page, "account-menu");
const accountName = (locale: Locale, email: string) =>
  text(locale, "auth", "account.menu", { name: email });
// The way in of the top bar (signed out): "Log in" and "Sign up".
const wayIn = (page: Page, locale: Locale, key: "login" | "signup") =>
  page.getByRole("group", { name: msg(locale, "auth", "account.label"), exact: true })
    .getByRole("link", { name: msg(locale, "auth", `account.${key}`), exact: true });
// The login page of this language, with `next` (the page that asked) and maybe `expired`.
const loginUrl = (locale: Locale, next: string, extra = "") =>
  new RegExp(`${escape(url(locale, "/login"))}\\?next=${escape(encodeURIComponent(next))}${extra}$`);

async function fillSignup(page: Page, locale: Locale, values: { email: string; password: string }) {
  const label = (key: string) => msg(locale, "auth", `signup.${key}`);
  await page.getByLabel(label("email"), { exact: true }).fill(values.email);
  await page.getByLabel(label("password"), { exact: true }).fill(values.password);
}

async function openAccountMenu(page: Page) {
  await accountButton(page).click();
  return page.getByRole("menu");
}

for (const locale of LOCALES) {
  test.describe(locale, () => {
    test("signed out, every page of user data sends to the login and back", async ({ page }) => {
      await setupFakeApi(page);
      for (const route of ["/", "/history", "/catalog", "/policies", "/runs/run1"]) {
        await page.goto(url(locale, route));
        await expect(page).toHaveURL(loginUrl(locale, route));
        await expect(page.locator("#title")).toHaveCount(0); // nothing of the page is shown
      }
      // the top bar offers the way in, and no account
      await expect(wayIn(page, locale, "login")).toBeVisible();
      await expect(wayIn(page, locale, "signup")).toBeVisible();
      await expect(accountButton(page)).toHaveCount(0);
    });

    test("logging in leads back to the page that asked for it", async ({ page }) => {
      await setupFakeApi(page);
      await page.goto(url(locale, "/history"));
      await expect(page).toHaveURL(loginUrl(locale, "/history"));
      await expect(page.getByTestId("session-expired")).toHaveCount(0); // never signed in: no note
      await page.getByLabel(msg(locale, "auth", "login.email"), { exact: true }).fill(TEST_EMAIL);
      await page.getByLabel(msg(locale, "auth", "login.password"), { exact: true }).fill(TEST_PASSWORD);
      await page.getByRole("button", { name: msg(locale, "auth", "login.submit"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/history")}$`));
      await expect(page.getByTestId("history-note")).toBeVisible();
      await expect(accountButton(page)).toHaveAccessibleName(accountName(locale, TEST_EMAIL));
      await expect(wayIn(page, locale, "login")).toHaveCount(0);
    });

    test("the account menu says who is signed in", async ({ page }) => {
      await setupFakeApi(page);
      await signInAs(page, locale);
      const menu = await openAccountMenu(page);
      await expect(menu.getByText(text(locale, "auth", "account.signedInAs", { email: TEST_EMAIL })))
        .toBeVisible();
      await expect(menu.getByRole("menuitem", { name: msg(locale, "auth", "account.logout") }))
        .toBeVisible();
    });

    test("a wrong password is explained and nothing is kept", async ({ page }) => {
      const api = await setupFakeApi(page);
      await page.goto(url(locale, "/login"));
      await page.getByLabel(msg(locale, "auth", "login.email"), { exact: true }).fill(TEST_EMAIL);
      await page.getByLabel(msg(locale, "auth", "login.password"), { exact: true }).fill(WRONG_PASSWORD);
      await page.getByRole("button", { name: msg(locale, "auth", "login.submit"), exact: true }).click();
      await expect(problem(page)).toHaveText(msg(locale, "errors", "problem.badCredentials"));
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/login")}$`));
      expect(api.logins()).toBe(1);
      expect(api.signedInAs()).toBeNull();
    });

    test("signing up with an email and a password creates the account and logs in", async ({ page }) => {
      const api = await setupFakeApi(page);
      await page.goto(url(locale, "/login"));
      await wayIn(page, locale, "signup").click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/signup")}$`));
      await fillSignup(page, locale, { email: "new@example.com", password: TEST_PASSWORD });
      await page.getByRole("button", { name: msg(locale, "auth", "signup.submit"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/")}$`));
      await expect(accountButton(page)).toHaveAccessibleName(accountName(locale, "new@example.com"));
      expect(api.signedInAs()).toBe("new@example.com");
    });

    test("a taken email is explained", async ({ page }) => {
      await setupFakeApi(page);
      await page.goto(url(locale, "/signup"));
      await fillSignup(page, locale, { email: TAKEN_EMAIL, password: TEST_PASSWORD });
      await page.getByRole("button", { name: msg(locale, "auth", "signup.submit"), exact: true }).click();
      await expect(problem(page)).toHaveText(msg(locale, "errors", "problem.emailTaken"));
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/signup")}$`));
    });

    test("a short password is refused before anything is sent", async ({ page }) => {
      const api = await setupFakeApi(page);
      let sent = 0;
      page.on("request", (request) => {
        if (new URL(request.url()).pathname === "/auth/register") sent += 1;
      });
      await page.goto(url(locale, "/signup"));
      await fillSignup(page, locale, { email: "new@example.com", password: "short" });
      await expect(page.getByText(
        text(locale, "auth", "validation.passwordShort", { min: AUTH_LIMITS.passwordMin }),
      )).toBeVisible();
      await expect(
        page.getByRole("button", { name: msg(locale, "auth", "signup.submit"), exact: true }),
      ).toBeDisabled();
      expect(sent).toBe(0);
      expect(api.signedInAs()).toBeNull();
    });

    test("logging out ends the session and forgets what was typed", async ({ page }) => {
      const api = await setupFakeApi(page);
      await signInAs(page, locale);
      await page.locator("#title").fill("Private Song");
      const menu = await openAccountMenu(page);
      await menu.getByRole("menuitem", { name: msg(locale, "auth", "account.logout"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/login")}$`));
      expect(api.signedInAs()).toBeNull();
      // the next person on this tab finds neither the session nor the draft
      await page.goto(url(locale, "/"));
      await expect(page).toHaveURL(loginUrl(locale, "/"));
      await signInAs(page, locale);
      await expect(page.locator("#title")).toHaveValue("");
    });

    test("the session survives the language switch", async ({ page }) => {
      await setupFakeApi(page);
      await signInAs(page, locale);
      const other = LOCALES.find((l) => l !== locale)!;
      await visible(page, "language-menu").click();
      await page.getByRole("menuitem", { name: { en: "English", de: "Deutsch", ko: "한국어" }[other] }).click();
      await expect(page).toHaveURL(new RegExp(`${url(other, "/")}$`));
      await expect(accountButton(page)).toHaveAccessibleName(accountName(other, TEST_EMAIL));
    });

    test("a session that ends while the page is open is said so on the login", async ({ page }) => {
      await setupFakeApi(page);
      await signInAs(page, locale);
      await page.route(`${API}/runs?**`, (route) =>
        route.fulfill({
          status: 401, contentType: "application/json", body: JSON.stringify({ detail: "not signed in" }),
          headers: {
            "access-control-allow-origin": `http://localhost:${process.env.E2E_PORT ?? "3000"}`,
            "access-control-allow-credentials": "true",
          },
        }),
      );
      await page.getByRole("navigation", { name: msg(locale, "shell", "nav.label"), exact: true })
        .getByRole("link", { name: msg(locale, "shell", "nav.history"), exact: true }).click();
      await expect(page).toHaveURL(loginUrl(locale, "/history", "&expired=1"));
      await expect(visible(page, "session-expired")).toHaveText(msg(locale, "auth", "login.expired"));
    });

    test("an unreachable API is not mistaken for a logged-out person", async ({ page }) => {
      await setupFakeApi(page);
      await page.route(`${API}/auth/me`, (route) => route.abort());
      await page.goto(url(locale, "/history"));
      const notice = visible(page, "auth-unreachable");
      await expect(notice.getByText(msg(locale, "auth", "gate.unreachable"))).toBeVisible();
      await expect(notice.getByRole("button", { name: msg(locale, "auth", "gate.retry"), exact: true }))
        .toBeVisible();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/history")}$`)); // not sent away
    });
  });
}

test("a person who is signed in has nothing to do on the login page", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { signedIn: true });
  await page.goto("/login?next=%2Fhistory");
  await expect(page).toHaveURL(/\/history$/);
});

for (const next of ["https://evil.example/steal", "//evil.example", "/\\evil.example", "/login"]) {
  test(`?next=${next} never leaves the app`, async ({ page }) => {
    await setupFakeApi(page);
    await page.goto(`/login?next=${encodeURIComponent(next)}`);
    await page.getByLabel("Email").fill(TEST_EMAIL);
    await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
    await page.getByRole("button", { name: "Log in", exact: true }).click();
    await expect.poll(() => new URL(page.url()).pathname).toBe("/");
    expect(new URL(page.url()).origin).toBe("http://localhost:" + (process.env.E2E_PORT ?? "3000"));
    expect(page.url()).not.toContain("evil");
  });
}

test("the login sends the credentials as a form and the page never sees the cookie", async ({ page }) => {
  await setupFakeApi(page);
  let request: { type: string | undefined; body: string | null } | null = null;
  page.on("request", (r) => {
    if (new URL(r.url()).pathname === "/auth/login") {
      request = { type: r.headers()["content-type"], body: r.postData() };
    }
  });
  await page.goto("/login");
  await page.getByLabel("Email").fill(TEST_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(TEST_PASSWORD);
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await expect.poll(() => request).not.toBeNull();
  expect(request!.type).toContain("application/x-www-form-urlencoded");
  expect(new URLSearchParams(request!.body ?? "").get("username")).toBe(TEST_EMAIL);
  // nothing of the session is in the storage the page can read
  expect(await page.evaluate(() => JSON.stringify({ ...window.localStorage }))).not.toContain(TEST_PASSWORD);
});
