import { Suspense } from "react";

import { AccessCodeGate } from "@/components/access-code-gate";
import { CatalogScreen } from "@/components/catalog/catalog-screen";
import { PageShell } from "@/components/page-shell";

export const metadata = { title: "Catalog" };

// `?id=` is set after an upload, so a reload shows the same catalog again.
async function CatalogContent({
  searchParams,
}: {
  searchParams: Promise<{ id?: string | string[] }>;
}) {
  const { id } = await searchParams;
  return (
    <AccessCodeGate>
      <CatalogScreen initialId={typeof id === "string" ? id : null} />
    </AccessCodeGate>
  );
}

export default function CatalogPage({
  searchParams,
}: {
  searchParams: Promise<{ id?: string | string[] }>;
}) {
  // Reading the search params happens inside Suspense (cacheComponents).
  return (
    <PageShell width="wide">
      <Suspense fallback={null}>
        <CatalogContent searchParams={searchParams} />
      </Suspense>
    </PageShell>
  );
}
