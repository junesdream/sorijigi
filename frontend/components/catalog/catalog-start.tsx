"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { AlbumForm } from "@/components/catalog/album-form";
import { CatalogUploadCard } from "@/components/catalog/catalog-upload-card";
import { loadCsvDraft } from "@/lib/catalog-draft";
import { NARROW } from "@/lib/layout";

// Where a catalog starts: the album form, and the CSV upload folded away as "Advanced". A CSV that
// was picked earlier (a draft) keeps the fold open, so it is not hidden when the person comes back.
export function CatalogStart({ onCreated }: { onCreated: (catalogId: string) => void }) {
  const t = useTranslations("catalog.start");
  const [csvOpen, setCsvOpen] = useState(() => loadCsvDraft() !== null);
  return (
    <div className={`${NARROW} flex flex-col gap-6`}>
      <AlbumForm onCreated={onCreated} />
      <details
        open={csvOpen}
        onToggle={(e) => setCsvOpen(e.currentTarget.open)}
        data-testid="catalog-advanced"
        className="w-full"
      >
        <summary className="cursor-pointer text-base underline underline-offset-4">
          {t("advanced")}
        </summary>
        <div className="mt-4">
          <CatalogUploadCard onCreated={onCreated} />
        </div>
      </details>
    </div>
  );
}
