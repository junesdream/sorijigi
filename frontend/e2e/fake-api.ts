import type { Page, Route } from "@playwright/test";

import { audioCheckFake, type AudioCheckFake } from "./fake-audio-check";
import type { RecordedReview, ReviewCatalog } from "./review-catalog";

// A small in-memory stand-in for the backend, enough for the pages under test. Every run it
// creates is "done" (no stream, so nothing would call a model). It records what was sent, so a
// test can say "one run was created", "the file was read once".
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "*",
  "access-control-allow-methods": "*",
};

// A 2 second mono 16-bit WAV: the header is real, the samples are silence.
export const WAV_SECONDS = 2;
export function wavFile(seconds = WAV_SECONDS): Buffer {
  const data = Buffer.alloc(22050 * 2 * seconds);
  const header = Buffer.alloc(44);
  header.write("RIFF", 0);
  header.writeUInt32LE(36 + data.length, 4);
  header.write("WAVEfmt ", 8);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20); // PCM
  header.writeUInt16LE(1, 22); // mono
  header.writeUInt32LE(22050, 24);
  header.writeUInt32LE(22050 * 2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36);
  header.writeUInt32LE(data.length, 40);
  return Buffer.concat([header, data]);
}

// The file part of a multipart upload: what lies between the blank line after the part headers
// and the next boundary.
function csvOf(body: Buffer | null): string | null {
  const match = body?.toString("utf8").match(/\r\n\r\n([\s\S]*?)\r\n--/);
  return match ? match[1] : null;
}

type Run = { run_id: string; input: Record<string, unknown>; audio_file: object | null };

export type FakeApi = {
  reviews: () => RecordedReview[]; // POST /runs/{id}/review calls, when a review catalog is served
  runsCreated: () => number;
  audioReads: () => number;
  catalogsCreated: () => number;
  catalogCsv: () => string | null; // the CSV of the last POST /catalogs
  audioJobs: AudioCheckFake; // the audio check jobs (check mode)
};

// `audioCheck`: the server runs AUDIO_MODE=check. Its runs are still waiting for the review (the
// audio can only be added to an unfinished run); `failFirst` and `busy` script the audio job.
export type FakeOptions = { audioCheck?: { failFirst?: boolean; busy?: boolean; notFlagged?: boolean; noDetector?: boolean; stems?: boolean } };

// `report`: every run the fake API serves has this report (a finished run), else no report.
// `review`: a catalog whose tracks wait for their review (see review-catalog.ts).
export async function setupFakeApi(
  page: Page, report?: object, review?: ReviewCatalog, options: FakeOptions = {},
): Promise<FakeApi> {
  const audioJobs = audioCheckFake(options.audioCheck);
  const runs = new Map<string, Run>();
  let catalogs = 0;
  let lastCsv: string | null = null;
  let audioReads = 0;

  const json = (route: Route, body: unknown, status = 200) =>
    route.fulfill({ status, headers: CORS, contentType: "application/json", body: JSON.stringify(body) });

  await page.route(`${API}/**`, async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    const method = request.method();
    if (method === "OPTIONS") return route.fulfill({ status: 204, headers: CORS });
    const reviewed = review?.handle(pathname, method, method === "POST" ? request.postDataJSON() : null);
    if (reviewed) return json(route, reviewed.body, reviewed.status);

    const job = audioJobs.handle(pathname, method);
    if (job) {
      return route.fulfill({
        status: job.status, contentType: "application/json", body: JSON.stringify(job.body),
        headers: { ...CORS, "access-control-expose-headers": "*", ...job.headers },
      });
    }
    if (pathname === "/health") {
      return json(route, { status: "ok", audio_mode: options.audioCheck ? "check" : "light" });
    }
    if (pathname === "/auth/check") return json(route, { ok: true });
    if (pathname === "/runs" && method === "GET") {
      return json(route, { runs: [], total: 0, limit: 20, offset: 0 });
    }
    if (pathname === "/runs" && method === "POST") {
      const run_id = `run${runs.size + 1}`;
      runs.set(run_id, { run_id, input: request.postDataJSON(), audio_file: null });
      return json(route, { run_id, status: "created" }, 201);
    }
    const audio = pathname.match(/^\/runs\/([^/]+)\/audio-info$/);
    if (audio && method === "POST") {
      const run = runs.get(audio[1]);
      if (!run) return json(route, { detail: "unknown run" }, 404);
      audioReads += 1;
      run.audio_file = {
        format: "WAV", duration_s: WAV_SECONDS, sample_rate: 22050, channels: 1,
        size_bytes: wavFile().length, tags: {}, note: "Similarity check needs full mode.",
      };
      return json(route, run.audio_file);
    }
    const one = pathname.match(/^\/runs\/([^/]+)$/);
    if (one && method === "GET") {
      const run = runs.get(one[1]);
      if (!run) return json(route, { detail: "unknown run" }, 404);
      return json(route, {
        run_id: run.run_id, status: options.audioCheck ? "review_required" : "done",
        audio_check: audioJobs.jobOf(run.run_id), created_at: "2026-12-05T10:00:00Z", input: run.input,
        total_cost_usd: 0, cost_complete: true, needs_recheck: false, audio_file: run.audio_file,
        report: report ?? null,
        usage: (report as { usage?: unknown[] } | undefined)?.usage ?? [],
      });
    }
    if (pathname === "/catalogs" && method === "POST") {
      catalogs += 1;
      lastCsv = csvOf(request.postDataBuffer());
      return json(route, { catalog_id: "cat1", budget_usd: 1, runs: [] }, 201);
    }
    if (pathname === "/catalogs/cat1") {
      return json(route, {
        catalog_id: "cat1", created_at: "2026-12-05T10:00:00Z", budget_usd: 1, total_cost_usd: 0,
        cost_complete: true,
        tracks: [{
          row: 1, run_id: "run1", title: "Draft Song", artist: "Test Artist",
          target_platforms: ["spotify"], ai_tool: "suno", status: "created", total_cost_usd: 0,
          cost_complete: true,
        }],
      });
    }
    return json(route, { detail: "not found" }, 404);
  });

  return {
    reviews: () => review?.reviews() ?? [],
    runsCreated: () => runs.size,
    audioReads: () => audioReads,
    catalogsCreated: () => catalogs,
    catalogCsv: () => lastCsv,
    audioJobs,
  };
}
