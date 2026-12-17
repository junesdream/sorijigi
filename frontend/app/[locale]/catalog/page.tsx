import { Suspense } from "react";

import { AuthGate } from "@/components/auth/auth-gate";
import { CatalogScreen } from "@/components/catalog/catalog-screen";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

export async function generateMetadata({ params }: PageProps<"/[locale]/catalog">) {
  return pageMetadata(params, "catalog");
}

// `?id=` is set after an upload, so a reload shows the same catalog again.
async function CatalogContent({
  searchParams,
}: {
  searchParams: Promise<{ id?: string | string[] }>;
}) {
  const { id } = await searchParams;
  return (
    <AuthGate>
      <CatalogScreen initialId={typeof id === "string" ? id : null} />
    </AuthGate>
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
