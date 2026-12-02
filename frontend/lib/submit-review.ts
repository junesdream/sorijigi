import { api } from "@/lib/api";
import { detailText } from "@/lib/detail-text";
import type { ReviewDecision } from "@/lib/review-decision";

export type ReviewResult =
  | { kind: "done" } // the backend finished the run: the final report is stored
  | { kind: "error"; message: string; reload: boolean };

export async function submitReview(runId: string, decision: ReviewDecision): Promise<ReviewResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/review", {
      params: { path: { run_id: runId } },
      body: decision,
    });
    if (data) return { kind: "done" };
    const status = response.status;
    if (status === 409) {
      return { kind: "error", message: detailText(error, "The run is not waiting for a review."), reload: true };
    }
    if (status === 401) return { kind: "error", message: "The access code was rejected.", reload: false };
    const message =
      status === 422 || status === 429
        ? detailText(error, "The review was refused.")
        : `Unexpected error (HTTP ${status}).`;
    return { kind: "error", message, reload: false };
  } catch {
    return { kind: "error", message: "API unreachable", reload: false };
  }
}
