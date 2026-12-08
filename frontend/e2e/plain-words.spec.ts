import { expect, test, type Page, type Route } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";
import { makeDraftReport, makeReport } from "./report-fixture";

// The texts a newcomer needs (docs/reviews/2026-12-08-novice-ux.md): who reviews, what now, how
// long, what the cost and the audio are. The fake API serves one run, "run1", in the state asked.
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };
const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, headers: CORS, contentType: "application/json", body: JSON.stringify(body) });

function runView(status: string, report: { track: object } | null) {
  return {
    run_id: "run1", status, created_at: "2026-12-08T10:00:00Z",
    input: report?.track ?? makeReport("allowed").track, report,
    total_cost_usd: 0.04, cost_complete: true, needs_recheck: false, audio_file: null, usage: [],
  };
}

async function openRun(page: Page, status: string, report: { track: object } | null) {
  await setupFakeApi(page);
  await page.route(`${API}/runs/run1`, (route) =>
    route.request().method() === "GET" ? json(route, runView(status, report)) : route.fallback());
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).waitFor();
  await page.goto("/runs/run1");
}

test("the access code card tells a newcomer whom to ask", async ({ page }) => {
  await setupFakeApi(page);
  await page.goto("/");
  await expect(page.getByText("Ask the developer for an access code")).toBeVisible();
});

test("the review is explained and the banner leads to it", async ({ page }) => {
  await openRun(page, "review_required", makeDraftReport({}));
  const form = page.getByTestId("review-form");
  await expect(form).toBeVisible();
  await expect(form).not.toBeInViewport(); // below the report, which is why the banner links to it
  await expect(form).toContainText("You are the reviewer: the agent only drafts, you decide.");
  await expect(form).toContainText("Approve");
  await expect(form).toContainText("you can prepare the upload pack");
  await expect(form).toContainText("The AI tool license cannot be changed");
  await expect(form).toContainText("has no upload pack");

  await page.getByRole("link", { name: "Go to your review" }).click();
  await expect(page).toHaveURL(/#review$/);
  await expect(form).toBeInViewport();
});

test("after the review the page says what now", async ({ page }) => {
  await openRun(page, "done", makeReport("allowed"));
  await expect(page.getByTestId("what-now")).toContainText("The report is final");
  await expect(page.getByTestId("upload-pack")).toBeVisible();
});

test("a rejected report says what now and has no upload pack", async ({ page }) => {
  await openRun(page, "done", { ...makeReport("allowed"), status: "rejected" } as never);
  await expect(page.getByTestId("what-now")).toContainText("You rejected this report");
  await expect(page.getByTestId("upload-pack")).toHaveCount(0);
});

test("a blocked license says what to do", async ({ page }) => {
  await openRun(page, "done", makeReport("not_allowed"));
  await expect(page.getByTestId("license-what-now")).toContainText("What now:");
  await expect(page.getByTestId("license-what-now")).toContainText("release without earning money");
});

test("unclear says what to do, and only when something is unclear", async ({ page }) => {
  await openRun(page, "review_required", makeDraftReport({ verdicts: { spotify: "unclear" } }));
  await expect(page.getByTestId("unclear-what-now")).toContainText("ask the platform or your distributor");
  await page.unroute(`${API}/runs/run1`);
  await page.route(`${API}/runs/run1`, (route) =>
    route.request().method() === "GET"
      ? json(route, runView("review_required", makeDraftReport({})))
      : route.fallback());
  await page.reload();
  await expect(page.getByTestId("glance")).toBeVisible();
  await expect(page.getByTestId("unclear-what-now")).toHaveCount(0);
});

test("the upload pack says what now", async ({ page }) => {
  await openRun(page, "done", makeReport("allowed"));
  await page.route(`${API}/runs/run1/upload-pack`, (route) => json(route, {
    run_id: "run1", generated_at: "2026-12-08T10:05:00Z", model: "m", removed_items: 0,
    markdown: "# Pack", disclaimer: "Not legal advice.", skipped: [],
    platforms: [{
      platform: "spotify", verdict: "allowed_with_conditions", ai_disclosure: "Made with AI.",
      disclosure_sources: [],
      checklist: [{ id: "c1", check: "spotify", kind: "obligation", text: "Tell the distributor." }],
    }],
  }, 201));
  await page.getByRole("button", { name: "Prepare upload pack" }).click();
  await expect(page.getByTestId("pack-what-now")).toContainText("go through its checklist");
});

test("a running check shows the time per check, the cost note and the audio purpose", async ({ page }) => {
  await setupFakeApi(page);
  await page.route(`${API}/runs/run1`, (route) =>
    route.request().method() === "GET" ? json(route, runView("created", null)) : route.fallback());
  await page.route(`${API}/runs/run1/stream`, () => {}); // an open stream without events
  await signIn(page, "/runs/run1");
  await expect(page.getByText("Each check takes about 23–90 s.")).toBeVisible();
  await expect(page.getByText("What the AI answers for this check cost.")).toBeVisible();
  await expect(page.getByTestId("audio-upload")).toContainText("This does not change the result");
});

test("the audio field of the form says it does not change the result", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await expect(page.getByTestId("audio-section")).toContainText("This does not change the result");
  await expect(page.getByTestId("audio-section")).not.toContainText("full mode");
});

test("the history says who sees the runs and what the cost is", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/history");
  await expect(page.getByTestId("history-note")).toContainText(
    "Everyone who has the access code sees these runs",
  );
});

test("the catalog explains the budget", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Load example album" }).click();
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  await expect(page.getByText(/the most this catalog may spend/)).toBeVisible();
});
