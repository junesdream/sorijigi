import Link from "next/link";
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
    <PageShell wide>
      <Link
        href="/"
        className="self-start rounded text-sm underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        Check a single track
      </Link>
      <Suspense fallback={null}>
        <CatalogContent searchParams={searchParams} />
      </Suspense>
    </PageShell>
  );
}
