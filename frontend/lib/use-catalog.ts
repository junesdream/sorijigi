"use client";

import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { getPathname, useRouter } from "@/i18n/navigation";
import { useProblemText, type ApiProblem } from "@/lib/api-problem";
import { forgetCatalog, recallCatalog, rememberCatalog } from "@/lib/catalog-draft";
import { fetchCatalog, type CatalogLoadError, type CatalogViewData } from "@/lib/fetch-catalog";
import { openRunStream, type StreamOutcome } from "@/lib/run-stream";
import { useCatalogErrorText } from "@/lib/use-catalog-error";

type Stream = ReturnType<typeof openRunStream>;

const SETTLE_TRIES = 10;
const SETTLE_DELAY_MS = 300;

// Tracks the queue starts: never started, or stopped half way. A run in another state is
// running elsewhere, waiting for its review, finished or failed (open it to resume).
const STARTABLE = new Set(["created", "interrupted"]);

// Why the queue stopped, as data: the hook turns it into text in the language of the page.
type QueueNote = { kind: "budget" } | { kind: "stopped"; problem: ApiProblem };

function failureNote(outcome: Extract<StreamOutcome, { kind: "failed" }>): QueueNote {
  return outcome.status === 429
    ? { kind: "budget" }
    : { kind: "stopped", problem: outcome.problem };
}

// State of the catalog page: the stored catalog (GET /catalogs/{id}) and a queue that streams
// its tracks one after another through the same run stream as a single check. A track stops at
// its human review (the run is "waiting for review"), then the next one starts; reviewing is
// done afterwards on the run page. At most one stream is open, and leaving the page stops it
// (finished steps stay saved, the track is resumable).
//
// The catalog on show is remembered for the tab (sessionStorage): the "Catalog" link of the menu
// has no `?id=`, and without this the upload form would come back and the CSV would have to be
// uploaded again. The id of the URL wins over the remembered one. The page is only rendered in
// the browser (access gate), so reading it in the initial state is safe.
export function useCatalog(initialId: string | null) {
  const router = useRouter();
  const locale = useLocale();
  const t = useTranslations("catalog.queue");
  const errorText = useCatalogErrorText();
  const problemText = useProblemText();
  // The URL of this page for a catalog, with the language prefix (/de/catalog?id=...).
  const catalogUrl = useCallback(
    (id?: string) => {
      const path = getPathname({ href: "/catalog", locale });
      return id ? `${path}?id=${id}` : path;
    },
    [locale],
  );
  const [catalogId, setCatalogId] = useState(() => initialId ?? recallCatalog());
  const [view, setView] = useState<CatalogViewData | null>(null);
  const [loadError, setLoadError] = useState<CatalogLoadError | null>(null);
  const [running, setRunning] = useState(false);
  const [currentRunId, setCurrentRunId] = useState<string | null>(null);
  const [note, setNote] = useState<QueueNote | null>(null);
  const stream = useRef<Stream | null>(null);
  const busy = useRef(false);
  const stopRequested = useRef(false);
  const latest = useRef(0); // only the newest load may set the state

  const refresh = useCallback(async (id: string): Promise<CatalogViewData | null> => {
    const seq = ++latest.current;
    const result = await fetchCatalog(id);
    if (seq !== latest.current) return "view" in result ? result.view : null;
    if ("error" in result) {
      setLoadError(result.error);
      return null;
    }
    setLoadError(null);
    setView(result.view);
    return result.view;
  }, []);

  // After a stream ended the server may still say "running" for a moment (it saves the final
  // status when the stream is closed, also right after a Stop): reload until it does not.
  const settle = useCallback(
    async (id: string, runId: string) => {
      for (let i = 0; i < SETTLE_TRIES; i++) {
        const loaded = await refresh(id);
        if (loaded?.tracks.find((t) => t.run_id === runId)?.status !== "running") return;
        await new Promise((resolve) => setTimeout(resolve, SETTLE_DELAY_MS));
      }
    },
    [refresh],
  );

  useEffect(() => {
    if (!catalogId) return;
    rememberCatalog(catalogId);
    // Restored without an id in the URL: put it there (replace, no new history entry), so a
    // reload or a shared link shows the same catalog.
    if (!initialId) router.replace(`/catalog?id=${catalogId}`, { scroll: false });
    let cancelled = false;
    void fetchCatalog(catalogId).then((result) => {
      if (cancelled) return;
      if ("error" in result) setLoadError(result.error);
      else setView(result.view);
    });
    return () => {
      cancelled = true;
    };
  }, [catalogId, initialId, router]);

  useEffect(
    () => () => {
      stopRequested.current = true;
      stream.current?.abort();
    },
    [],
  );

  const open = useCallback((id: string) => {
    setView(null);
    setLoadError(null);
    setNote(null);
    setCatalogId(id);
    window.history.replaceState(null, "", catalogUrl(id));
  }, [catalogUrl]);

  const reset = useCallback(() => {
    if (busy.current) return;
    forgetCatalog();
    setCatalogId(null);
    setView(null);
    setLoadError(null);
    setNote(null);
    window.history.replaceState(null, "", catalogUrl());
  }, [catalogUrl]);

  const runQueue = useCallback(async () => {
    if (!catalogId || busy.current) return;
    busy.current = true;
    stopRequested.current = false;
    setRunning(true);
    setNote(null);
    try {
      const fresh = await refresh(catalogId);
      const queue = (fresh?.tracks ?? []).filter((t) => STARTABLE.has(t.status));
      for (const track of queue) {
        if (stopRequested.current) break;
        setCurrentRunId(track.run_id);
        const opened = openRunStream(track.run_id, (event) => {
          // A finished check changes the verdicts and the cost of the table.
          if (event.event === "node_finished") void refresh(catalogId);
        });
        stream.current = opened;
        const outcome = await opened.done;
        stream.current = null;
        await settle(catalogId, track.run_id);
        if (outcome.kind === "aborted") break;
        if (outcome.kind === "failed") {
          setNote(failureNote(outcome));
          break;
        }
      }
    } finally {
      busy.current = false;
      setRunning(false);
      setCurrentRunId(null);
    }
  }, [catalogId, refresh, settle]);

  const stop = useCallback(() => {
    stopRequested.current = true;
    stream.current?.abort();
  }, []);

  const reload = useCallback(() => {
    if (catalogId) void refresh(catalogId);
  }, [catalogId, refresh]);

  let noteText: string | null = null;
  if (note?.kind === "budget") noteText = t("budget");
  else if (note) noteText = t("stopped", { message: problemText(note.problem) });
  return {
    catalogId,
    view,
    loadError: loadError ? errorText(loadError) : null,
    running,
    currentRunId,
    note: noteText,
    open,
    reset,
    runQueue,
    stop,
    reload,
  };
}
