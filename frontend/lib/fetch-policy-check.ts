import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { detailText } from "@/lib/detail-text";

export type PolicyCheckData = components["schemas"]["PolicyCheck"];
export type SnapshotCheckData = components["schemas"]["SnapshotCheck"];

// `check: null` = no check has been run yet (404 of /policy-checks/latest).
export type CheckLoad = { check: PolicyCheckData | null } | { error: string };

export async function fetchLatestCheck(): Promise<CheckLoad> {
  try {
    const { data, response } = await api.GET("/policy-checks/latest");
    if (data) return { check: data };
    if (response.status === 404) return { check: null };
    if (response.status === 401) return { error: "The access code was rejected." };
    return { error: `Could not load the policy check (HTTP ${response.status}).` };
  } catch {
    return { error: "API unreachable" };
  }
}

export async function fetchCheck(checkId: string): Promise<CheckLoad> {
  try {
    const { data, response } = await api.GET("/policy-checks/{check_id}", {
      params: { path: { check_id: checkId } },
    });
    if (data) return { check: data };
    if (response.status === 401) return { error: "The access code was rejected." };
    return { error: `Could not load the policy check (HTTP ${response.status}).` };
  } catch {
    return { error: "API unreachable" };
  }
}

// 409 = a check is already running (a second tab, or a double click): the page then polls that
// one, so it is not an error.
export type StartResult = { kind: "started" } | { kind: "running" } | { kind: "error"; message: string };

export async function startCheck(): Promise<StartResult> {
  try {
    const { data, error, response } = await api.POST("/policy-checks");
    if (data) return { kind: "started" };
    const status = response.status;
    if (status === 409) return { kind: "running" };
    if (status === 401) return { kind: "error", message: "The access code was rejected." };
    if (status === 429) {
      return { kind: "error", message: detailText(error, "A rate limit or the daily budget is used up.") };
    }
    return { kind: "error", message: `Unexpected error (HTTP ${status}).` };
  } catch {
    return { kind: "error", message: "API unreachable" };
  }
}

export type ReviewResult = { check: PolicyCheckData } | { error: string };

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
    if (status === 401) return { error: "The access code was rejected." };
    if (status === 409 || status === 422 || status === 404) {
      return { error: detailText(error, "The review was refused.") };
    }
    return { error: `Unexpected error (HTTP ${status}).` };
  } catch {
    return { error: "API unreachable" };
  }
}
