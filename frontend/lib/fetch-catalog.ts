import { api } from "@/lib/api";
import { UNREACHABLE, type ApiProblem } from "@/lib/api-problem";
import type { components } from "@/lib/api-types";

export type CatalogViewData = components["schemas"]["CatalogView"];
export type CatalogTrackData = components["schemas"]["CatalogTrack"];

// A failed load as data; `useCatalogErrorText()` (lib/use-catalog-error.ts) turns it into text.
export type CatalogLoadError = { code: "notFound" } | ApiProblem;
export type CatalogLoad = { view: CatalogViewData } | { error: CatalogLoadError };

// GET /catalogs/{id} as a plain function (no React state), so effects can await it first.
export async function fetchCatalog(catalogId: string): Promise<CatalogLoad> {
  try {
    const { data, response } = await api.GET("/catalogs/{catalog_id}", {
      params: { path: { catalog_id: catalogId } },
    });
    if (data) return { view: data };
    if (response.status === 404) return { error: { code: "notFound" } };
    return { error: { code: "unexpected", status: response.status } };
  } catch {
    return { error: UNREACHABLE };
  }
}
