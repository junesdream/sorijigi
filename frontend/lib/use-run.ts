"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { fetchRun, type LoadResult } from "@/lib/fetch-run";
import { errorFromStatus, type RunError } from "@/lib/run-error";
import { applyEvent, stepsFromView, type RunViewData, type Steps } from "@/lib/run-steps";
import { openRunStream, type RunEvent } from "@/lib/run-stream";

const SETTLE_TRIES = 10;
const SETTLE_DELAY_MS = 300;

type Stream = ReturnType<typeof openRunStream>;

// State of one run page: the stored run (GET /runs/{id}) plus the live stream.
// On mount: created or interrupted -> the stream starts by itself; review_required, done, error
// -> only the stored state; running -> another tab streams it. At most one stream is open:
// start() ignores calls while one is open, and a stream is only started after the run was
// loaded in an effect that was not cleaned up (React StrictMode runs the first one twice).
// The initial "loading" state is just view === null; state is only set after an await.
export function useRun(runId: string) {
  const [view, setView] = useState<RunViewData | null>(null);
  const [steps, setSteps] = useState<Steps>({});
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<RunError | null>(null);
  const stream = useRef<Stream | null>(null);

  // Puts a loaded run into the state. Only called from async callbacks, never synchronously
  // from an effect body.
  const apply = useCallback((result: LoadResult): RunViewData | null => {
    if ("error" in result) {
      setError(result.error);
      return null;
    }
    setView(result.view);
    setSteps(stepsFromView(result.view));
    return result.view;
  }, []);

  // After a stream ended: reload; right after a Stop the server may still say "running".
  const settle = useCallback(async () => {
    for (let i = 0; i < SETTLE_TRIES; i++) {
      const data = apply(await fetchRun(runId));
      if (!data || data.status !== "running") return;
      await new Promise((resolve) => setTimeout(resolve, SETTLE_DELAY_MS));
    }
  }, [runId, apply]);

  const start = useCallback(() => {
    if (stream.current) return;
    setError(null);
    setStreaming(true);
    const opened = openRunStream(runId, (event: RunEvent) => {
      const now = Date.now(); // outside the updater, which must stay pure
      setSteps((current) => applyEvent(current, event, now));
      if (event.event === "error") setError({ kind: "other", message: event.data.message });
    });
    stream.current = opened;
    void opened.done.then(async (outcome) => {
      if (stream.current !== opened) return; // unmounted
      stream.current = null;
      setStreaming(false);
      if (outcome.kind === "failed") {
        setError(errorFromStatus(outcome.status, outcome.message));
      }
      await settle();
    });
  }, [runId, settle]);

  useEffect(() => {
    let cancelled = false;
    void fetchRun(runId).then((result) => {
      if (cancelled) return;
      const data = apply(result);
      if (data && (data.status === "created" || data.status === "interrupted")) start();
    });
    return () => {
      cancelled = true;
      stream.current?.abort(); // leaving the page stops the run (it stays resumable)
      stream.current = null;
    };
  }, [runId, apply, start]);

  const stop = useCallback(() => stream.current?.abort(), []);
  const reload = useCallback(async () => {
    setError(null);
    apply(await fetchRun(runId));
  }, [runId, apply]);

  // After a failed load ("API unreachable"): load again and start like on first load.
  const retry = useCallback(async () => {
    setError(null);
    const data = apply(await fetchRun(runId));
    if (data && (data.status === "created" || data.status === "interrupted")) start();
  }, [runId, apply, start]);

  return { view, steps, streaming, error, stop, resume: start, reload, retry };
}
