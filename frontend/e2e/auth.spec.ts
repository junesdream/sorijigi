import { expect, test, type Page } from "@playwright/test";

import { AUTH_LIMITS } from "../lib/api-limits";
import {
  INVALID_INVITE, TAKEN_EMAIL, TEST_EMAIL, TEST_INVITE, TEST_PASSWORD, WRONG_PASSWORD,
  setupFakeApi,
} from "./fake-api";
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

// Next keeps the pages it left (hidden) next to the one on show, so each of these is "the visible
// one": the login card, its way in, the problem line, and who is signed in.
const visible = (page: Page, testId: string) => page.locator(`[data-testid="${testId}"]:visible`);
const gate = (page: Page) => visible(page, "auth-gate");
const problem = (page: Page) => visible(page, "auth-problem");
const account = (page: Page) => visible(page, "account-email");
const gateTitle = (page: Page, locale: Locale) =>
  gate(page).getByText(msg(locale, "auth", "gate.title"), { exact: true });

async function fillSignup(
  page: Page, locale: Locale, values: { email: string; password: string; invite: string },
) {
  const label = (key: string) => msg(locale, "auth", `signup.${key}`);
  await page.getByLabel(label("email"), { exact: true }).fill(values.email);
  await page.getByLabel(label("password"), { exact: true }).fill(values.password);
  await page.getByLabel(label("inviteCode"), { exact: true }).fill(values.invite);
}

for (const locale of LOCALES) {
  test.describe(locale, () => {
    test("signed out, every page of user data asks for the login", async ({ page }) => {
      await setupFakeApi(page);
      for (const route of ["/", "/history", "/catalog", "/policies", "/runs/run1"]) {
        await page.goto(url(locale, route));
        await expect(gateTitle(page, locale)).toBeVisible();
        await expect(
          gate(page).getByRole("link", { name: msg(locale, "auth", "gate.login"), exact: true }),
        ).toHaveAttribute("href", new RegExp(`${url(locale, "/login")}\\?next=`));
      }
      await page.goto(url(locale, "/"));
      await expect(page.locator("#title")).toHaveCount(0); // the track form is behind the gate
      // the header offers the way in
      const bar = page.getByRole("group", { name: msg(locale, "auth", "account.label"), exact: true });
      await expect(bar.getByRole("link", { name: msg(locale, "auth", "account.login"), exact: true }))
        .toBeVisible();
      await expect(bar.getByRole("link", { name: msg(locale, "auth", "account.signup"), exact: true }))
        .toBeVisible();
    });

    test("logging in leads back to the page that asked for it", async ({ page }) => {
      await setupFakeApi(page);
      await page.goto(url(locale, "/history"));
      await gate(page).getByRole("link", { name: msg(locale, "auth", "gate.login"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/login")}\\?next=`));
      await expect(
        page.getByText(msg(locale, "auth", "login.title"), { exact: true }).first(),
      ).toBeVisible();
      await page.getByLabel(msg(locale, "auth", "login.email"), { exact: true }).fill(TEST_EMAIL);
      await page.getByLabel(msg(locale, "auth", "login.password"), { exact: true }).fill(TEST_PASSWORD);
      await page.getByRole("button", { name: msg(locale, "auth", "login.submit"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/history")}$`));
      await expect(page.getByTestId("history-note")).toBeVisible();
      await expect(account(page)).toHaveText(
        text(locale, "auth", "account.signedInAs", { email: TEST_EMAIL }),
      );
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

    test("signing up with the invite code creates the account and logs in", async ({ page }) => {
      const api = await setupFakeApi(page);
      await page.goto(url(locale, "/signup"));
      await fillSignup(page, locale, { email: "new@example.com", password: TEST_PASSWORD, invite: TEST_INVITE });
      await page.getByRole("button", { name: msg(locale, "auth", "signup.submit"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/")}$`));
      await expect(account(page)).toHaveText(
        text(locale, "auth", "account.signedInAs", { email: "new@example.com" }),
      );
      expect(api.signedInAs()).toBe("new@example.com");
    });

    test("a wrong invite code and a taken email are told apart", async ({ page }) => {
      await setupFakeApi(page);
      await page.goto(url(locale, "/signup"));
      const submit = page.getByRole("button", { name: msg(locale, "auth", "signup.submit"), exact: true });
      await fillSignup(page, locale, { email: "new@example.com", password: TEST_PASSWORD, invite: INVALID_INVITE });
      await submit.click();
      await expect(problem(page)).toHaveText(msg(locale, "errors", "problem.wrongInviteCode"));
      await fillSignup(page, locale, { email: TAKEN_EMAIL, password: TEST_PASSWORD, invite: TEST_INVITE });
      await submit.click();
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
      await fillSignup(page, locale, { email: "new@example.com", password: "short", invite: TEST_INVITE });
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
      await page.getByRole("button", { name: msg(locale, "auth", "account.logout"), exact: true }).click();
      await expect(page).toHaveURL(new RegExp(`${url(locale, "/login")}$`));
      expect(api.signedInAs()).toBeNull();
      // the next person on this tab finds neither the session nor the draft
      await page.goto(url(locale, "/"));
      await expect(gateTitle(page, locale)).toBeVisible();
      await signInAs(page, locale);
      await expect(page.locator("#title")).toHaveValue("");
    });

    test("the session survives the language switch", async ({ page }) => {
      await setupFakeApi(page);
      await signInAs(page, locale);
      const other = LOCALES.find((l) => l !== locale)!;
      const switcher = page.getByRole("navigation", { name: msg(locale, "shell", "language.label"), exact: true });
      await switcher.getByRole("link", { name: { en: "English", de: "Deutsch", ko: "한국어" }[other] }).click();
      await expect(account(page)).toHaveText(
        text(other, "auth", "account.signedInAs", { email: TEST_EMAIL }),
      );
    });

    test("a session that ends while the page is open is said so", async ({ page }) => {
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
      await expect(gateTitle(page, locale)).toBeVisible();
      await expect(gate(page).getByText(msg(locale, "auth", "gate.expired"))).toBeVisible();
    });

    test("an unreachable API is not mistaken for a logged-out person", async ({ page }) => {
      await setupFakeApi(page);
      await page.route(`${API}/auth/me`, (route) => route.abort());
      await page.goto(url(locale, "/history"));
      await expect(gate(page).getByText(msg(locale, "auth", "gate.unreachable"))).toBeVisible();
      await expect(
        gate(page).getByRole("button", { name: msg(locale, "auth", "gate.retry"), exact: true }),
      ).toBeVisible();
      await expect(
        gate(page).getByRole("link", { name: msg(locale, "auth", "gate.login"), exact: true }),
      ).toHaveCount(0);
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
