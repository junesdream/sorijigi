import { useTranslations } from "next-intl";

import { api } from "@/lib/api";
import { problemFromStatus, UNREACHABLE, type ApiProblem } from "@/lib/api-problem";
import { detailText } from "@/lib/detail-text";
import type { ReviewDecision } from "@/lib/review-decision";

// Why a review was not stored, as data: the component turns it into text with
// `useReviewProblemText()`. `detail` is the server's own (English) sentence, shown behind a
// translated one.
export type ReviewProblem =
  | ApiProblem
  | { code: "notWaiting" } // 409: the run is not waiting for a review
  | { code: "refused"; detail: string | null }; // 422

export type ReviewResult =
  | { kind: "done" } // the backend finished the run: the final report is stored
  | { kind: "error"; problem: ReviewProblem; reload: boolean };

export async function submitReview(runId: string, decision: ReviewDecision): Promise<ReviewResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/review", {
      params: { path: { run_id: runId } },
      body: decision,
    });
    if (data) return { kind: "done" };
    const status = response.status;
    if (status === 409) return { kind: "error", problem: { code: "notWaiting" }, reload: true };
    if (status === 422) {
      return { kind: "error", problem: { code: "refused", detail: detailText(error, "") || null }, reload: false };
    }
    return { kind: "error", problem: problemFromStatus(status), reload: false };
  } catch {
    return { kind: "error", problem: UNREACHABLE, reload: false };
  }
}

export function useReviewProblemText(): (problem: ReviewProblem) => string {
  const t = useTranslations("review.problem");
  const generic = useTranslations("errors.problem");
  return (problem) => {
    switch (problem.code) {
      case "notWaiting":
        return t("notWaiting");
      case "refused":
        return problem.detail ? t("refusedDetail", { detail: problem.detail }) : t("refused");
      case "unexpected":
        return generic("unexpected", { status: problem.status });
      default:
        return generic(problem.code);
    }
  };
}
