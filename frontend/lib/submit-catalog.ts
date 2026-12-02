import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type CatalogRowIssue = components["schemas"]["CatalogRowError"];

export type SubmitCatalogResult =
  | { kind: "created"; catalogId: string }
  | { kind: "rejected"; detail: string; errors: CatalogRowIssue[] } // nothing was created
  | { kind: "error"; message: string };

// Multipart upload through the typed client (the generated body type says `file: string`, the
// serializer turns the File into real form data, like the audio upload).
export async function submitCatalog(file: File): Promise<SubmitCatalogResult> {
  try {
    const { data, error, response } = await api.POST("/catalogs", {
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
      return {
        kind: "rejected",
        detail: body?.detail ?? "The file was rejected.",
        errors: body?.errors ?? [],
      };
    }
    if (response.status === 429) {
      return { kind: "error", message: body?.detail ?? "Too many requests. Try again later." };
    }
    if (response.status === 401) return { kind: "error", message: "The access code was rejected." };
    return { kind: "error", message: `Unexpected error (HTTP ${response.status}).` };
  } catch {
    return { kind: "error", message: "API unreachable" };
  }
}
