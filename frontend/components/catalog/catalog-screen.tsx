"use client";

import { BulkApprove } from "@/components/catalog/bulk-approve";
import { CatalogControls } from "@/components/catalog/catalog-controls";
import { CatalogTable } from "@/components/catalog/catalog-table";
import { CatalogUploadCard } from "@/components/catalog/catalog-upload-card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useCatalog } from "@/lib/use-catalog";
import { Loading } from "@/components/equalizer";

// The catalog page: upload first, then the overview with the queue that checks every track.
export function CatalogScreen({ initialId }: { initialId: string | null }) {
  const catalog = useCatalog(initialId);

  if (!catalog.catalogId) return <CatalogUploadCard onCreated={catalog.open} />;

  if (!catalog.view) {
    return catalog.loadError ? (
      <Alert variant="destructive" className="w-full">
        <AlertDescription className="flex flex-col items-start gap-3">
          <p>{catalog.loadError}</p>
          <Button variant="outline" size="sm" onClick={catalog.reset}>
            Upload a catalog
          </Button>
        </AlertDescription>
      </Alert>
    ) : (
      <Loading />
    );
  }

  return (
    <div className="flex w-full flex-col gap-6">
      <p className="font-mono text-xs break-all text-muted-foreground">
        Catalog {catalog.view.catalog_id}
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
