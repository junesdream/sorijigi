import { api } from "@/lib/api";
import type { components } from "@/lib/api-types";

export type CatalogViewData = components["schemas"]["CatalogView"];
export type CatalogTrackData = components["schemas"]["CatalogTrack"];

export type CatalogLoad = { view: CatalogViewData } | { error: string };

// GET /catalogs/{id} as a plain function (no React state), so effects can await it first.
export async function fetchCatalog(catalogId: string): Promise<CatalogLoad> {
  try {
    const { data, response } = await api.GET("/catalogs/{catalog_id}", {
      params: { path: { catalog_id: catalogId } },
    });
    if (data) return { view: data };
    if (response.status === 404) return { error: "Catalog not found." };
    return { error: `Could not load the catalog (HTTP ${response.status}).` };
  } catch {
    return { error: "API unreachable" };
  }
}
