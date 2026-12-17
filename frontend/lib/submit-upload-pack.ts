import { useTranslations } from "next-intl";

import { api } from "@/lib/api";
import { problemFromStatus, UNREACHABLE, type ApiProblem } from "@/lib/api-problem";
import type { components } from "@/lib/api-types";
import { detailText } from "@/lib/detail-text";

export type UploadPack = components["schemas"]["UploadPack"];

// Why no pack came back, as data: the component turns it into text with
// `usePackProblemText()`. `detail` is the server's own (English) sentence, shown behind a
// translated one.
export type PackProblem =
  | ApiProblem
  | { code: "notFound" } // 404
  | { code: "refused"; detail: string | null }; // 409 (run not done, rejected), 502

export type PackResult =
  | { kind: "done"; pack: UploadPack }
  | { kind: "error"; problem: PackProblem; reload: boolean };

// POST /runs/{id}/upload-pack: the first call asks the model (a few seconds), later calls return
// the stored pack. Needs a run that is done with an approved report.
export async function submitUploadPack(runId: string): Promise<PackResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/upload-pack", {
      params: { path: { run_id: runId } },
    });
    if (data) return { kind: "done", pack: data };
    const status = response.status;
    if (status === 404) return { kind: "error", problem: { code: "notFound" }, reload: false };
    if (status === 409 || status === 502) {
      const detail = detailText(error, "") || null;
      // 409: the run is not what this page thinks (not done, rejected): show its real state.
      return { kind: "error", problem: { code: "refused", detail }, reload: status === 409 };
    }
    return { kind: "error", problem: problemFromStatus(status), reload: false };
  } catch {
    return { kind: "error", problem: UNREACHABLE, reload: false };
  }
}

export function usePackProblemText(): (problem: PackProblem) => string {
  const t = useTranslations("uploadPack.problem");
  const generic = useTranslations("errors.problem");
  return (problem) => {
    switch (problem.code) {
      case "notFound":
        return t("notFound");
      case "refused":
        return problem.detail ? t("refusedDetail", { detail: problem.detail }) : t("refused");
      case "unexpected":
        return generic("unexpected", { status: problem.status });
      default:
        return generic(problem.code);
    }
  };
}
