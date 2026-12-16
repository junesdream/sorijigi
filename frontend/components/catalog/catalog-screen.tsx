"use client";

import { useTranslations } from "next-intl";

import { BulkApprove } from "@/components/catalog/bulk-approve";
import { CatalogControls } from "@/components/catalog/catalog-controls";
import { CatalogTable } from "@/components/catalog/catalog-table";
import { CatalogStart } from "@/components/catalog/catalog-start";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useCatalog } from "@/lib/use-catalog";
import { Loading } from "@/components/equalizer";

// The catalog page: the album form first (the CSV upload is folded away), then the overview with
// the queue that checks every track.
export function CatalogScreen({ initialId }: { initialId: string | null }) {
  const t = useTranslations("catalog.screen");
  const catalog = useCatalog(initialId);

  if (!catalog.catalogId) return <CatalogStart onCreated={catalog.open} />;

  if (!catalog.view) {
    return catalog.loadError ? (
      <Alert variant="destructive" className="w-full">
        <AlertDescription className="flex flex-col items-start gap-3">
          <p>{catalog.loadError}</p>
          <Button variant="outline" size="sm" onClick={catalog.reset}>
            {t("startNew")}
          </Button>
        </AlertDescription>
      </Alert>
    ) : (
      <Loading />
    );
  }

  return (
    <div className="flex w-full flex-col gap-6">
      <p className="font-mono text-sm break-all text-muted-foreground">
        {t("catalogId", { id: catalog.view.catalog_id })}
      </p>
      <CatalogControls
        view={catalog.view}
        running={catalog.running}
        note={catalog.note}
        onRun={catalog.runQueue}
        onStop={catalog.stop}
        onNew={catalog.reset}
      />
      <BulkApprove view={catalog.view} running={catalog.running} onDone={catalog.reload} />
      <CatalogTable view={catalog.view} currentRunId={catalog.currentRunId} />
      {catalog.loadError && (
        <Alert variant="destructive">
          <AlertDescription>{catalog.loadError}</AlertDescription>
        </Alert>
      )}
    </div>
  );
}
