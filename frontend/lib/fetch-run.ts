import { api } from "@/lib/api";
import { errorFromStatus, type RunError } from "@/lib/run-error";
import type { RunViewData } from "@/lib/run-steps";

export type LoadResult = { view: RunViewData } | { error: RunError };

// GET /runs/{id} as a plain function (no React state), so effects can await it and only then
// set state.
export async function fetchRun(runId: string): Promise<LoadResult> {
  try {
    const { data, response } = await api.GET("/runs/{run_id}", {
      params: { path: { run_id: runId } },
    });
    if (data) return { view: data };
    const status = response.status;
    return { error: errorFromStatus(status, `Could not load the run (HTTP ${status}).`) };
  } catch {
    return { error: errorFromStatus(undefined, "") };
  }
}
