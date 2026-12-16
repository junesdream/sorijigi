import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { test, type Page, type Route } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";
import { makeReport } from "./report-fixture";

// Not a test: before/after screenshots for the readability review (docs/reviews/), plus a list
// of the smallest text on every page. It only runs with
//   READABILITY=before|after npx playwright test e2e/readability-shots.spec.ts
// Both projects run (1280 and 390 px wide). The fake API serves example data.
const PHASE = process.env.READABILITY;
const OUT = path.join(process.cwd(), "..", "docs", "reviews", "2026-12-16-ui-readability");
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const CORS = { "access-control-allow-origin": "*", "access-control-allow-headers": "*" };

const verdict = (check: string, v = "allowed") => ({ check, verdict: v, monetization: "allowed" });
const withLicense = [verdict("license"), verdict("spotify", "allowed_with_conditions"), verdict("youtube_channel")];
const withoutLicense = withLicense.slice(1);
const track = (row: number, title: string, status: string, verdicts: object[]) => ({
  row, run_id: `run${row}`, title, artist: "Nova Lane", target_platforms: ["spotify", "youtube_channel"],
  ai_tool: title.includes("no AI tool") ? "none" : "suno", status, verdicts,
  total_cost_usd: status === "created" ? 0 : 0.2, cost_complete: true,
});

const CATALOG = {
  catalog_id: "cat1", created_at: "2026-12-05T10:00:00Z", budget_usd: 5, total_cost_usd: 0.8,
  cost_complete: true,
  tracks: [
    track(1, "Midnight Drive", "done", withLicense),
    track(2, "Quiet Hands (no AI tool)", "done", withoutLicense),
    track(3, "Paper Planes", "review_required", withLicense),
    track(4, "Glass Hour (no AI tool)", "review_required", withoutLicense),
    track(5, "Late Bus", "created", []),
    track(6, "Dawn (no AI tool)", "created", []),
  ],
};

const HISTORY = {
  runs: [
    { run_id: "run1", title: "Midnight Drive", artist: "Nova Lane", status: "done", verdicts: withLicense,
      total_cost_usd: 0.2, cost_complete: true, needs_recheck: true, created_at: "2026-12-05T10:00:00Z" },
    { run_id: "run2", title: "Paper Planes", artist: "Nova Lane", status: "review_required",
      verdicts: withLicense, total_cost_usd: 0.21, cost_complete: true, needs_recheck: false,
      catalog_id: "cat1", created_at: "2026-12-04T10:00:00Z" },
    { run_id: "run3", title: "Late Bus", artist: "Nova Lane", status: "error", verdicts: [],
      total_cost_usd: 0, cost_complete: true, needs_recheck: false, created_at: "2026-12-03T10:00:00Z" },
  ],
  total: 3, limit: 20, offset: 0,
};

const snapshot = (file: string, status: string, extra: object = {}) => ({
  file, source: file.split("_")[0], title: `${file} policy`, url: "https://example.com/policy",
  as_of: "2026-12-01", status, changes: [], changes_omitted: 0, assessment_reused: false, ...extra,
});
const POLICY_CHECK = {
  check_id: "pc1", status: "done", created_at: "2026-12-10T10:00:00Z",
  finished_at: "2026-12-10T10:02:00Z", model: "example-model", cost_usd: 0.04,
  disclaimer: "Not legal advice.",
  summary: { total: 3, unchanged: 1, changed: 1, relevant: 1, not_comparable: 1, errors: 0 },
  snapshots: [
    snapshot("spotify_ai_policy.md", "changed", {
      changes: [{
        section: "AI disclosure", kind: "changed", before: "Tell the distributor about AI parts.",
        after: "Tell the distributor about AI parts and the tool.", diff: "- parts\n+ parts and the tool",
      }],
      assessment: {
        relevant: true, topics: ["ai_disclosure"], confidence: "medium",
        summary: "The distributor must now also be told which AI tool was used.",
        reasoning: "The new sentence adds a disclosure duty.",
      },
    }),
    snapshot("deezer_ai_policy.md", "unchanged"),
    snapshot("suno_terms.md", "not_comparable", { note: "The page layout changed too much." }),
  ],
};

const json = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: CORS, contentType: "application/json", body: JSON.stringify(body) });

// Routes added after setupFakeApi answer first.
async function serveExamples(page: Page) {
  await page.route(`${API}/**`, (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname === "/catalogs/cat1") return json(route, CATALOG);
    if (pathname === "/runs/run1") return json(route, RUN);
    if (pathname === "/runs" && route.request().method() === "GET") return json(route, HISTORY);
    if (pathname === "/policy-checks/latest" || pathname === "/policy-checks/pc1") {
      return json(route, POLICY_CHECK);
    }
    return route.fallback();
  });
}

const REPORT = makeReport("allowed");
const RUN = {
  run_id: "run1", status: "done", created_at: "2026-12-05T10:00:00Z", input: REPORT.track,
  total_cost_usd: 0.2, cost_complete: true, needs_recheck: false, audio_file: null, usage: [],
  report: REPORT,
};

const PAGES: [string, string][] = [
  ["home", "/"],
  ["catalog", "/catalog?id=cat1"],
  ["history", "/history"],
  ["policies", "/policies"],
  ["help", "/help"],
  ["report", "/runs/run1"],
  ["check", "/runs/run1/checks/spotify"],
];

// Text of every visible element, with its pixel size: what is smaller than a limit is listed.
async function smallText(page: Page) {
  return page.evaluate(() => {
    const found: { size: number; text: string; tag: string }[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.textContent?.trim() ?? "";
      const el = node.parentElement;
      if (!text || !el || !el.checkVisibility() || el.closest("nextjs-portal, script, style")) continue;
      const size = parseFloat(getComputedStyle(el).fontSize);
      if (size < 16) found.push({ size, text: text.slice(0, 60), tag: el.tagName.toLowerCase() });
    }
    return found;
  });
}

test("readability screenshots", async ({ page }, info) => {
  test.skip(!PHASE, "only with READABILITY=before|after");
  test.setTimeout(180_000);
  const width = info.project.name === "desktop" ? 1280 : 390;
  fs.mkdirSync(OUT, { recursive: true });
  await setupFakeApi(page);
  await serveExamples(page);
  await signIn(page);
  await page.locator("#access-code").waitFor({ state: "detached" });
  const audit: Record<string, { size: number; text: string; tag: string }[]> = {};
  const overflow: Record<string, boolean> = {};
  for (const [name, url] of PAGES) {
    await page.goto(url);
    await page.addStyleTag({ content: "nextjs-portal { display: none !important; }" });
    await page.waitForLoadState("networkidle");
    if (name === "home") await page.getByRole("button", { name: "Load example" }).click();
    await page.waitForTimeout(400);
    await page.screenshot({
      path: path.join(OUT, `${PHASE}-${name}-${width}.png`), fullPage: true,
    });
    audit[name] = await smallText(page);
    overflow[name] = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
  }
  const file = process.env.READABILITY_AUDIT ?? path.join(os.tmpdir(), "readability-audit");
  fs.mkdirSync(file, { recursive: true });
  fs.writeFileSync(path.join(file, `${PHASE}-${width}.json`), JSON.stringify({ audit, overflow }, null, 1));
});
