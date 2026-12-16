"use client";

import { useState, type ChangeEvent, type FormEvent } from "react";

import { CatalogProblem, problemOf, type Problem } from "@/components/catalog/catalog-problem";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EXAMPLE_CSV_FILENAME, EXAMPLE_CSV_HREF } from "@/lib/catalog-example";
import {
  clearCsvDraft, csvDraftToFile, loadCsvDraft, saveCsvDraft,
} from "@/lib/catalog-draft";
import { formatBytes } from "@/lib/format";
import { submitCatalog } from "@/lib/submit-catalog";
import { Equalizer } from "@/components/equalizer";

const MAX_BYTES = 128 * 1024; // only to save a round trip: the server decides

// The advanced way to start a catalog: a CSV with one row per track (max 20), checked as a whole
// by the server. The album form builds the same kind of file.
// The picked file is kept as a draft (its text, in sessionStorage) until the catalog exists, so
// leaving the page does not lose it. The gate renders this only in the browser.
export function CatalogUploadCard({ onCreated }: { onCreated: (catalogId: string) => void }) {
  const [file, setFile] = useState<File | null>(() => {
    const draft = loadCsvDraft();
    return draft ? csvDraftToFile(draft) : null;
  });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  async function pick(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0] ?? null;
    const tooLarge = picked !== null && picked.size > MAX_BYTES;
    // Read the file first and show it as selected only once its draft is saved: a reload right
    // after "Selected: ..." appears must find the draft (the Advanced fold opens for it).
    const text = picked && !tooLarge ? await picked.text() : null;
    setFile(picked);
    setProblem(
      tooLarge ? { message: "The file is too large. The limit is 128 KiB.", issues: [] } : null,
    );
    if (picked && text !== null) saveCsvDraft({ name: picked.name, text });
    else clearCsvDraft();
  }

  function remove() {
    setFile(null);
    setProblem(null);
    clearCsvDraft();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!file || file.size > MAX_BYTES) return;
    setProblem(null);
    setBusy(true);
    const result = await submitCatalog(file);
    if (result.kind === "created") {
      clearCsvDraft();
      onCreated(result.catalogId); // this card is replaced by the overview
      return;
    }
    setBusy(false);
    setProblem(problemOf(result));
  }

  return (
    <Card className="w-full" data-testid="catalog-upload">
      <CardHeader>
        <CardTitle>Upload a CSV</CardTitle>
        <CardDescription>
          Check a whole release at once: a CSV with one row per track, up to 20 tracks. The columns
          are the fields of the single-track form. Separate several values in one cell with{" "}
          <code className="font-mono">|</code>, for example{" "}
          <code className="font-mono">spotify|deezer</code>. The whole file is checked first;
          if one row is wrong, nothing is created.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {problem && <CatalogProblem problem={problem} />}
          <div className="flex flex-col gap-2">
            <Label htmlFor="catalog-file">CSV file</Label>
            <Input
              id="catalog-file"
              type="file"
              accept=".csv,text/csv"
              onChange={pick}
              disabled={busy}
            />
            {file && (
              <p className="flex flex-wrap items-center gap-2 text-base" data-testid="catalog-selected">
                <span>
                  Selected: {file.name} ({formatBytes(file.size)})
                </span>
                <Button type="button" variant="ghost" size="sm" onClick={remove} disabled={busy}>
                  Remove
                </Button>
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={!file || busy || file.size > MAX_BYTES}>
              {busy ? <><Equalizer size="xs" />Creating…</> : "Create catalog"}
            </Button>
            <a
              href={EXAMPLE_CSV_HREF}
              download={EXAMPLE_CSV_FILENAME}
              className="rounded text-sm underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              data-testid="catalog-example"
            >
              Download an example CSV
            </a>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
