import { api } from "@/lib/api";
import type { ReviewDecision } from "@/lib/review-decision";

export type ReviewResult =
  | { kind: "done" } // the backend finished the run: the final report is stored
  | { kind: "error"; message: string; reload: boolean };

// FastAPI "detail" is a string (our errors) or a list of validation items (422 from Pydantic).
function detailText(error: unknown, fallback: string): string {
  const detail = (error as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item: { msg?: string }) => item.msg ?? "invalid").join("; ");
  }
  return fallback;
}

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
