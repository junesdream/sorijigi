import { expect, test, type Page, type Route } from "@playwright/test";

import { CORS, fakeJson, setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";
import { makeReport } from "./report-fixture";

// Regression (2026-12-20): a real run showed "API unreachable" after the license step and stopped,
// although the API was up and the run was resumable: the event stream's connection had broken
// (a reset in the browser; a reloading server or a proxy that cuts long responses do the same).
// The page now waits until the server released the run and resumes it by itself.
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const RUN = `${API}/runs/run1`;

function runView(status: string, withReport = false) {
  const report = makeReport("allowed");
  return {
    run_id: "run1", status, created_at: "2026-12-20T12:29:10Z", input: report.track,
    report: withReport ? report : null, total_cost_usd: 0.01, cost_complete: true,
    needs_recheck: false, audio_file: null, usage: [],
  };
}

const sse = (events: [string, object][]) =>
  events.map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join("");

// GET /runs/run1 answers `status()`; every stream call goes to `streams[n]` in turn.
async function fakeRun(page: Page, status: () => string, streams: ((route: Route) => unknown)[]) {
  await setupFakeApi(page);
  const calls = { stream: 0 };
  await page.route(RUN, (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const now = status();
    return fakeJson(route, runView(now, now === "done"));
  });
  await page.route(`${RUN}/stream`, (route) => streams[calls.stream++]?.(route));
  return calls;
}

test("a stream that breaks during a check reconnects by itself and the run goes on", async ({ page }) => {
  let state = "created";
  const calls = await fakeRun(page, () => state, [
    async (route) => {
      state = "interrupted"; // what the server stores when it notices the broken connection
      await route.abort("connectionreset");
    },
    async (route) => {
      state = "done";
      await route.fulfill({
        status: 200, headers: { ...CORS, "content-type": "text/event-stream" },
        body: sse([["node_started", { node: "license_check" }], ["done", { status: "draft" }]]),
      });
    },
  ]);
  await signIn(page, "/runs/run1");

  await expect(page.getByTestId("run-reconnecting")).toContainText("Reconnecting");
  await expect(page.getByTestId("run-reconnecting")).toHaveCount(0);
  await expect.poll(() => calls.stream).toBe(2);
  await expect(page.getByTestId("run-status")).toHaveText("Done");
  await expect(page.getByText("API unreachable")).toHaveCount(0);
});

test("while the server still holds the broken stream, the page waits instead of a 409", async ({ page }) => {
  let state = "created";
  let loadsAfterBreak = 0;
  const calls = await fakeRun(page, () => {
    // after the break: "running" twice (the server has not noticed yet), then released
    if (state === "broken") return ++loadsAfterBreak > 2 ? "interrupted" : "running";
    return state;
  }, [
    async (route) => {
      state = "broken";
      await route.abort("connectionreset");
    },
    async (route) => {
      state = "done";
      await route.fulfill({
        status: 200, headers: { ...CORS, "content-type": "text/event-stream" },
        body: sse([["done", { status: "draft" }]]),
      });
    },
  ]);
  await signIn(page, "/runs/run1");
  await expect(page.getByTestId("run-status")).toHaveText("Done", { timeout: 15_000 });
  expect(loadsAfterBreak).toBeGreaterThanOrEqual(3);
  expect(calls.stream).toBe(2); // no stream was opened while the server still said "running"
});

test("Stop during a reconnect stops it: no new stream, the run stays resumable", async ({ page }) => {
  let state = "created";
  const calls = await fakeRun(page, () => state, [
    async (route) => {
      state = "interrupted";
      await route.abort("connectionreset");
    },
  ]);
  await signIn(page, "/runs/run1");
  await expect(page.getByTestId("run-reconnecting")).toBeVisible();
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByTestId("run-reconnecting")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Resume" })).toBeVisible();
  await page.waitForTimeout(1500); // past the first reconnect delay
  expect(calls.stream).toBe(1);
});

test("an API that stays unreachable ends in the error, with Resume", async ({ page }) => {
  test.setTimeout(60_000); // the page waits about 30 s before it gives up
  let down = false;
  await setupFakeApi(page);
  await page.route(RUN, (route) =>
    down ? route.abort("connectionrefused") : fakeJson(route, runView("created")));
  await page.route(`${RUN}/stream`, async (route) => {
    down = true;
    await route.abort("connectionreset");
  });
  await signIn(page, "/runs/run1");
  await expect(page.getByTestId("run-reconnecting")).toBeVisible();
  await expect(page.getByText("API unreachable")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByTestId("run-reconnecting")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Resume" })).toBeVisible();
});
