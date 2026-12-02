import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";
import { detailText } from "@/lib/detail-text";

export type UploadPack = components["schemas"]["UploadPack"];

export type PackResult =
  | { kind: "done"; pack: UploadPack }
  | { kind: "error"; message: string; reload: boolean };

// POST /runs/{id}/upload-pack: the first call asks the model (a few seconds), later calls return
// the stored pack. Needs a run that is done with an approved report.
export async function submitUploadPack(runId: string): Promise<PackResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/upload-pack", {
      params: { path: { run_id: runId } },
    });
    if (data) return { kind: "done", pack: data };
    const status = response.status;
    if (status === 401) return { kind: "error", message: "The access code was rejected.", reload: false };
    if (status === 404) return { kind: "error", message: "Run not found.", reload: false };
    const known = status === 409 || status === 429 || status === 502;
    const message = known ? detailText(error, "The upload pack was refused.") : `Unexpected error (HTTP ${status}).`;
    // 409: the run is not what this page thinks (not done, rejected): show its real state.
    return { kind: "error", message, reload: status === 409 };
  } catch {
    return { kind: "error", message: "API unreachable", reload: false };
  }
}
