import { api } from "@/lib/api";
import { problemFromStatus, UNREACHABLE, type ApiProblem } from "@/lib/api-problem";
import type { components } from "@/lib/api-types";
import { detailText } from "@/lib/detail-text";

export type PolicyCheckData = components["schemas"]["PolicyCheck"];
export type SnapshotCheckData = components["schemas"]["SnapshotCheck"];

// A failed call as data; the page turns it into text (usePolicyProblemText). `detail` is the
// server's own English sentence (null when it sent none): shown only behind a translated one.
export type PolicyProblem =
  | ApiProblem
  | { code: "noCheckLoaded" }
  | { code: "rateLimit"; detail: string | null }
  | { code: "reviewRefused"; detail: string | null };

// The server's `detail`, or null when it sent none (detailText returns its fallback then).
function detailOf(error: unknown): string | null {
  const text = detailText(error, "");
  return text || null;
}

// `check: null` = no check has been run yet (404 of /policy-checks/latest).
export type CheckLoad = { check: PolicyCheckData | null } | { problem: PolicyProblem };

export async function fetchLatestCheck(): Promise<CheckLoad> {
  try {
    const { data, response } = await api.GET("/policy-checks/latest");
    if (data) return { check: data };
    if (response.status === 404) return { check: null };
    return { problem: problemFromStatus(response.status) };
  } catch {
    return { problem: UNREACHABLE };
  }
}

export async function fetchCheck(checkId: string): Promise<CheckLoad> {
  try {
    const { data, response } = await api.GET("/policy-checks/{check_id}", {
      params: { path: { check_id: checkId } },
    });
    if (data) return { check: data };
    return { problem: problemFromStatus(response.status) };
  } catch {
    return { problem: UNREACHABLE };
  }
}

// 409 = a check is already running (a second tab, or a double click): the page then polls that
// one, so it is not an error.
export type StartResult =
  | { kind: "started" }
  | { kind: "running" }
  | { kind: "error"; problem: PolicyProblem };

export async function startCheck(): Promise<StartResult> {
  try {
    const { data, error, response } = await api.POST("/policy-checks");
    if (data) return { kind: "started" };
    const status = response.status;
    if (status === 409) return { kind: "running" };
    if (status === 429) {
      return { kind: "error", problem: { code: "rateLimit", detail: detailOf(error) } };
    }
    return { kind: "error", problem: problemFromStatus(status) };
  } catch {
    return { kind: "error", problem: UNREACHABLE };
  }
}

export type ReviewResult = { check: PolicyCheckData } | { problem: PolicyProblem };

// One decision per call. The backend stores it as final (a second one for the same file is 409).
export async function submitPolicyReview(
  checkId: string,
  file: string,
  decision: "accept" | "dismiss",
  note: string,
): Promise<ReviewResult> {
  try {
    const { data, error, response } = await api.POST("/policy-checks/{check_id}/review", {
      params: { path: { check_id: checkId } },
      body: { decisions: [{ file, decision, note: note.trim() || null }] },
    });
    if (data) return { check: data };
    const status = response.status;
    if (status === 409 || status === 422 || status === 404) {
      return { problem: { code: "reviewRefused", detail: detailOf(error) } };
    }
    return { problem: problemFromStatus(status) };
  } catch {
    return { problem: UNREACHABLE };
  }
}
