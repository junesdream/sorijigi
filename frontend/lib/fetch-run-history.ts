import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type RunListData = components["schemas"]["RunList"];
export type RunSummaryData = components["schemas"]["RunSummary"];
export type RunStatusValue = components["schemas"]["RunStatus"];

export type HistoryLoad = { page: RunListData } | { error: string };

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
    if (response.status === 401) return { error: "The access code was rejected." };
    if (response.status === 429) return { error: "Too many requests. Wait a moment and retry." };
    return { error: `Could not load the history (HTTP ${response.status}).` };
  } catch {
    return { error: "API unreachable" };
  }
}
