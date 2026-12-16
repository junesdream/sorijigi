import type { components } from "@/lib/api-types";
import type { CatalogTrackData } from "@/lib/fetch-catalog";
import { fetchRun } from "@/lib/fetch-run";
import { blocksMonetization } from "@/lib/license-block";
import { toDecision } from "@/lib/review-decision";
import type { RunViewData } from "@/lib/run-steps";
import { submitReview, type ReviewProblem } from "@/lib/submit-review";

type Report = components["schemas"]["Report"];
type CheckResult = components["schemas"]["CheckResult"];

export type CleanTrack = { runId: string; title: string };

// The catalog table already knows the verdicts: a track that waits for its review and has only
// "allowed" verdicts and no license block is worth a look at its report. (The table does not say
// whether a check failed: that is read from the report, see isCleanReport.)
export function looksClean(track: CatalogTrackData): boolean {
  const verdicts = track.verdicts ?? [];
  return (
    track.status === "review_required" &&
    verdicts.length > 0 &&
    verdicts.every((finding) => finding.verdict === "allowed") &&
    !verdicts.some(
      (finding) => finding.check === "license" && finding.monetization === "not_allowed",
    )
  );
}

// The draft report of a clean track: every check "allowed", none stopped or failed (a failed
// check has an error and an "unclear" placeholder), no error of the run, and the AI tool license
// does not block monetization. If the person wants to earn money (`track.monetize`), no platform
// may answer "not_allowed" or "unclear" for monetization either: those answers are what a human
// has to look at. Read from the report as it is; nothing is derived from the text.
export function isCleanReport(report: Report | null | undefined): boolean {
  const checks = report?.checks ?? [];
  const monetize = report?.track.monetize ?? false;
  const platformBlocksMoney = (result: CheckResult) =>
    monetize &&
    result.check !== "license" &&
    (result.monetization === "not_allowed" || result.monetization === "unclear");
  return (
    !!report &&
    report.status === "draft" &&
    (report.errors ?? []).length === 0 &&
    checks.length > 0 &&
    checks.every(
      (result) =>
        result.verdict === "allowed" &&
        !result.error &&
        !blocksMonetization(result) &&
        !platformBlocksMoney(result),
    )
  );
}

export const isCleanRun = (view: RunViewData): boolean =>
  view.status === "review_required" && isCleanReport(view.report);

// Which of the tracks waiting for review are clean, judged by their draft report (one GET each,
// one after another: the API limits requests per IP). `waiting` counts all that wait.
export async function findCleanTracks(
  tracks: CatalogTrackData[],
): Promise<{ clean: CleanTrack[]; waiting: number }> {
  const waiting = tracks.filter((track) => track.status === "review_required");
  const clean: CleanTrack[] = [];
  for (const track of waiting.filter(looksClean)) {
    const loaded = await fetchRun(track.run_id);
    if ("view" in loaded && isCleanRun(loaded.view)) {
      clean.push({ runId: track.run_id, title: track.title });
    }
  }
  return { clean, waiting: waiting.length };
}

// `problem` is data: the component turns it into text with `useReviewProblemText()`.
export type BulkFailure = { title: string; problem: ReviewProblem };

// One POST /runs/{id}/review per track: "approve" without overrides and with `comment` (the
// review comment, in the language of the page), the same call as the review form makes. A track that is no longer waiting (409, for example reviewed in another tab) is
// listed and the rest goes on; any other error (rate limit, rejected access code, unreachable
// API) stops the loop, and the tracks after it stay untouched.
export async function approveTracks(
  tracks: CleanTrack[],
  comment: string,
  onProgress: (done: number) => void,
): Promise<{ approved: number; failures: BulkFailure[]; stopped: boolean }> {
  const decision = toDecision("approve", {}, comment);
  const failures: BulkFailure[] = [];
  let approved = 0;
  for (const [index, track] of tracks.entries()) {
    const result = await submitReview(track.runId, decision);
    if (result.kind === "done") approved += 1;
    else {
      failures.push({ title: track.title, problem: result.problem });
      if (!result.reload) {
        return { approved, failures, stopped: index < tracks.length - 1 };
      }
    }
    onProgress(index + 1);
  }
  return { approved, failures, stopped: false };
}
