import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { menu, signIn } from "./helpers";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

test("the home page offers two ways to start and the four steps in one list", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  const start = page.getByRole("region", { name: "Start a check" });
  await expect(start.getByRole("link", { name: /Check one track/ })).toBeVisible();
  await expect(start.getByRole("link", { name: /Check a whole album/ })).toBeVisible();
  const steps = page.getByRole("list", { name: "How it works" }).getByRole("listitem");
  await expect(steps).toHaveCount(4);
  await expect(steps.last()).toHaveText(/Get your upload pack/);
});

test("the four old feature cards are gone", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  for (const title of ["Single check", "Catalog", "Upload pack", "Policy watcher"]) {
    await expect(page.getByRole("heading", { name: title, exact: true })).toHaveCount(0);
  }
  await expect(page.getByRole("region", { name: "What you can do" })).toHaveCount(0);
});

test("Check one track scrolls to the form", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.locator("#title").waitFor();
  await page.evaluate(() => window.scrollTo(0, 0)); // signing in may have scrolled to the code field
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await page.getByRole("link", { name: /Check one track/ }).click();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
  await expect(page.locator("#title")).toBeInViewport();
  await expect(page).toHaveURL(/#new-check$/);
});

test("Check a whole album opens the album form", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.getByRole("link", { name: /Check a whole album/ }).click();
  await expect(page).toHaveURL(/\/catalog$/);
  await expect(page.getByTestId("album-form")).toBeVisible();
});

test("API status is silent when the service works and speaks when it does not", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.locator("#title").waitFor();
  await expect(page.getByTestId("api-unreachable")).toHaveCount(0);
  await expect(page.getByText("API: ok")).toHaveCount(0);

  const down = await page.context().newPage();
  await setupFakeApi(down);
  await down.route(`${API}/health`, (route) => route.abort());
  await signIn(down);
  await expect(down.getByTestId("api-unreachable")).toContainText("not reachable");
});

test("New here? leads to the help page", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.getByRole("link", { name: "Read the help page" }).click();
  await expect(page).toHaveURL(/\/help$/);
  await expect(page.getByRole("heading", { name: "Help", exact: true })).toBeVisible();
});

test("the help page needs no login: a signed-out visitor is not sent away", async ({ page }) => {
  await setupFakeApi(page);
  await page.goto("/help");
  await expect(page.getByRole("heading", { name: "Help", exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/help$/);
});

test("the Help link is in the menu and the page has its four parts", async ({ page }) => {
  await setupFakeApi(page);
  await page.goto("/login"); // signed out, a page of user data would send here anyway
  await menu(page, "Help");
  for (const part of ["How it works", "Reading the result", "Questions", "Glossary"]) {
    await expect(page.getByRole("heading", { name: part, exact: true })).toBeVisible();
  }
  await expect(page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Help" }))
    .toHaveAttribute("aria-current", "page");
});

test("the help page explains the words and the questions open and close", async ({ page }) => {
  await page.goto("/help");
  await expect(page.getByText("Content ID", { exact: true })).toBeVisible();
  const item = page.getByTestId("faq-item").filter({ hasText: "What does \"Approve\" do?" });
  const answer = item.getByText(/unlocks the upload pack/);
  await expect(answer).toBeHidden();
  await item.getByText("What does \"Approve\" do?").click();
  await expect(answer).toBeVisible();
  await item.getByText("What does \"Approve\" do?").click();
  await expect(answer).toBeHidden();
});
