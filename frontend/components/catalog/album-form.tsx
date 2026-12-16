"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { AlbumFields } from "@/components/catalog/album-fields";
import { AlbumTrackRow } from "@/components/catalog/album-track-row";
import { CatalogProblem, problemOf, type Problem } from "@/components/catalog/catalog-problem";
import { Equalizer } from "@/components/equalizer";
import { ExampleNotice } from "@/components/track-form/example-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { albumToCsv, hasErrors, validateAlbum } from "@/lib/album-csv";
import { clearAlbumDraft, loadAlbumDraft, saveAlbumDraft } from "@/lib/album-draft";
import {
  emptyAlbum, exampleAlbum, MAX_ALBUM_TRACKS, newTrack, sameAlbum, type AlbumTrack, type AlbumValues,
} from "@/lib/album-values";
import { downloadText } from "@/lib/download-text";
import { submitCatalog } from "@/lib/submit-catalog";

// The easy way to start a catalog: the album-wide fields once, then one small block per track.
// The form builds the CSV a person could upload and sends it through the same POST /catalogs, so
// the server checks it like any file. It is a draft (sessionStorage) until the catalog exists.
// The gate renders this only in the browser, so reading the draft in the initial state is safe.
export function AlbumForm({ onCreated }: { onCreated: (catalogId: string) => void }) {
  const [values, setValues] = useState<AlbumValues>(() => loadAlbumDraft() ?? emptyAlbum());
  const nextId = useRef(Math.max(0, ...values.tracks.map((t) => t.id)) + 1);
  const [attempted, setAttempted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  useEffect(() => saveAlbumDraft(values), [values]);

  const errors = validateAlbum(values);
  const shown = attempted ? errors : null;
  const example = sameAlbum(values, exampleAlbum());

  const change = (patch: Partial<AlbumValues>) => setValues((v) => ({ ...v, ...patch }));
  const changeTrack = (id: number, patch: Partial<AlbumTrack>) =>
    setValues((v) => ({ ...v, tracks: v.tracks.map((t) => (t.id === id ? { ...t, ...patch } : t)) }));

  function addTrack() {
    const id = nextId.current++; // outside the updater: an updater must not change anything else
    setValues((v) => ({ ...v, tracks: [...v.tracks, newTrack(id)] }));
  }

  function removeTrack(id: number) {
    setValues((v) => ({ ...v, tracks: v.tracks.filter((t) => t.id !== id) }));
  }

  function loadExample() {
    const album = exampleAlbum();
    nextId.current = Math.max(...album.tracks.map((t) => t.id)) + 1;
    setValues(album);
    setAttempted(false);
    setProblem(null);
  }

  function clearAlbum() {
    const album = emptyAlbum();
    nextId.current = Math.max(...album.tracks.map((t) => t.id)) + 1;
    setValues(album);
    setAttempted(false);
    setProblem(null);
    clearAlbumDraft();
  }

  // The CSV of the form, or null (and the problems shown) while the form is not complete. Sending
  // and downloading use this one function, so the file is the same.
  function csvOrShowProblems(): string | null {
    setAttempted(true);
    setProblem(null);
    return hasErrors(errors) ? null : albumToCsv(values);
  }

  function download() {
    const csv = csvOrShowProblems();
    if (csv) downloadText("album.csv", csv, "text/csv");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const csv = csvOrShowProblems();
    if (csv === null) return;
    setBusy(true);
    const file = new File([csv], "album.csv", { type: "text/csv" });
    const result = await submitCatalog(file);
    if (result.kind === "created") {
      clearAlbumDraft(); // the catalog exists: sending the same form again would make a second one
      onCreated(result.catalogId); // this form is replaced by the overview
      return;
    }
    setBusy(false);
    setProblem(problemOf(result));
  }

  return (
    <Card className="w-full" data-testid="album-form">
      <CardHeader>
        <CardTitle>Check an album</CardTitle>
        <CardDescription>
          Fill in what every track shares once, then add the tracks. Tick what was made with AI;
          everything not ticked counts as human, and a track with nothing ticked is checked as a
          fully human track. Up to {MAX_ALBUM_TRACKS} tracks.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-col gap-6" noValidate>
          {problem && <CatalogProblem problem={problem} />}
          <AlbumFields values={values} errors={shown} onChange={change} />
          <section className="flex flex-col gap-3">
            <h2 className="text-lg font-medium">Tracks</h2>
            <ul className="flex flex-col gap-3">
              {values.tracks.map((track, index) => (
                <AlbumTrackRow
                  key={track.id}
                  track={track}
                  index={index}
                  error={shown?.tracks[track.id]}
                  canRemove={values.tracks.length > 1}
                  onChange={(patch) => changeTrack(track.id, patch)}
                  onRemove={() => removeTrack(track.id)}
                />
              ))}
            </ul>
          </section>
          {example && <ExampleNotice onClear={clearAlbum} disabled={busy} />}
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              variant="outline"
              disabled={busy || values.tracks.length >= MAX_ALBUM_TRACKS}
              onClick={addTrack}
            >
              Add track
            </Button>
            <Button type="button" variant="outline" disabled={busy} onClick={loadExample}>
              Load example album
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? <><Equalizer size="xs" />Creating…</> : "Check album"}
            </Button>
            <Button type="button" variant="outline" disabled={busy} onClick={download}>
              Download as CSV
            </Button>
          </div>
          <p className="text-base text-muted-foreground">
            This creates the catalog. The checks start on the next screen.
          </p>
        </form>
      </CardContent>
    </Card>
  );
}
