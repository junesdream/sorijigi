import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type RunListData = components["schemas"]["RunList"];
export type RunSummaryData = components["schemas"]["RunSummary"];
export type RunStatusValue = components["schemas"]["RunStatus"];

// Why the page did not load, as data: the history screen turns it into text in the page's
// language (`history.problem` in messages/<locale>/history.json).
export type HistoryProblem =
  | { code: "accessCodeRejected" | "rateLimited" | "unreachable" }
  | { code: "loadFailed"; status: number };

export type HistoryLoad = { page: RunListData } | { problem: HistoryProblem };

// GET /runs as a plain function (no React state): one page, newest first, optionally one status.
export async function fetchRunHistory(
  limit: number,
  offset: number,
  status: RunStatusValue | null,
): Promise<HistoryLoad> {
  try {
    const { data, response } = await api.GET("/runs", {
      params: { query: { limit, offset, status: status ?? undefined } },
    });
    if (data) return { page: data };
    if (response.status === 401) return { problem: { code: "accessCodeRejected" } };
    if (response.status === 429) return { problem: { code: "rateLimited" } };
    return { problem: { code: "loadFailed", status: response.status } };
  } catch {
    return { problem: { code: "unreachable" } };
  }
}
