import { api } from "@/lib/api";
import { problemFromStatus, UNREACHABLE, type ApiProblem } from "@/lib/api-problem";
import type { components } from "@/lib/api-types";

export type CatalogRowIssue = components["schemas"]["CatalogRowError"];

// `detail` and the row messages are the server's own English text: the component shows them
// behind a translated sentence.
export type SubmitCatalogResult =
  | { kind: "created"; catalogId: string }
  | { kind: "rejected"; detail: string; errors: CatalogRowIssue[] } // nothing was created
  | { kind: "error"; problem: ApiProblem };

// Multipart upload through the typed client (the generated body type says `file: string`, the
// serializer turns the File into real form data, like the audio upload). `language` is the
// language of the page: the server uses it for rows without a `language` column.
export async function submitCatalog(
  file: File, language: components["schemas"]["Language"],
): Promise<SubmitCatalogResult> {
  try {
    const { data, error, response } = await api.POST("/catalogs", {
      params: { query: { language } },
      body: { file: file as unknown as string },
      bodySerializer: () => {
        const form = new FormData();
        form.append("file", file, file.name);
        return form;
      },
    });
    if (data) return { kind: "created", catalogId: data.catalog_id };
    const body = error as { detail?: string; errors?: CatalogRowIssue[] } | undefined;
    if (response.status === 413 || response.status === 422) {
      return { kind: "rejected", detail: body?.detail ?? "", errors: body?.errors ?? [] };
    }
    return { kind: "error", problem: problemFromStatus(response.status) };
  } catch {
    return { kind: "error", problem: UNREACHABLE };
  }
}
