"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { fetchRun, type LoadResult } from "@/lib/fetch-run";
import { errorFromStatus, type RunError } from "@/lib/run-error";
import { applyEvent, stepsFromView, type RunViewData, type Steps } from "@/lib/run-steps";
import { openRunStream, type RunEvent } from "@/lib/run-stream";

const SETTLE_TRIES = 10;
const SETTLE_DELAY_MS = 300;
// After the connection broke: when to look at the run again (about 30 s in all). The server
// releases a run once it notices the broken connection, at the latest with its next ping (15 s);
// a server that reloads is unreachable for a few seconds.
const RECONNECT_DELAYS_MS = [1000, 2000, 3000, 5000, 8000, 12000];
// Reconnects in a row without a single event in between: then the problem is not a hiccup.
const MAX_RECONNECTS = 3;

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

type Reconnect = "resumed" | "settled" | "stopped" | "unreachable";

// A load failure that is worth waiting out while reconnecting: no answer, the request limit, or
// a server or proxy that is (re)starting.
const passing = (error: RunError) =>
  error.kind === "network" || (error.kind === "other" && [429, 502, 503, 504].includes(error.status));

type Stream = ReturnType<typeof openRunStream>;

// State of one run page: the stored run (GET /runs/{id}) plus the live stream.
// On mount: created or interrupted -> the stream starts by itself; review_required, done, error
// -> only the stored state; running -> another tab streams it. At most one stream is open:
// start() ignores calls while one is open, and a stream is only started after the run was
// loaded in an effect that was not cleaned up (React StrictMode runs the first one twice).
// The initial "loading" state is just view === null; state is only set after an await.
// A stream that breaks before the run paused or ended (connection reset, a reloading server, a
// proxy that cuts long responses) is not an error: the run is checkpointed, so the page waits
// until the server released it and resumes it by itself. Only Stop or leaving the page stop it.
export function useRun(runId: string) {
  const [view, setView] = useState<RunViewData | null>(null);
  const [steps, setSteps] = useState<Steps>({});
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<RunError | null>(null);
  const [reconnecting, setReconnecting] = useState(false);
  const stream = useRef<Stream | null>(null);
  // Bumped by Stop and by leaving the page: a reconnect that was waiting then gives up.
  const generation = useRef(0);
  const reconnects = useRef(0);
  const startRef = useRef<() => void>(() => {});
  const cancelReconnect = useCallback(() => {
    generation.current++;
  }, []);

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

  // resumed: a new stream is open. settled: the stored run is shown (it paused or ended
  // meanwhile, or cannot be loaded). stopped: Stop, leaving the page, or too many breaks in a
  // row (the page then shows the stored, resumable run). unreachable: no answer for ~30 s.
  const reconnect = useCallback(async (): Promise<Reconnect> => {
    const mine = generation.current;
    if (++reconnects.current > MAX_RECONNECTS) return "stopped"; // Resume is still offered
    setReconnecting(true);
    try {
      for (const delay of RECONNECT_DELAYS_MS) {
        await sleep(delay);
        if (generation.current !== mine) return "stopped";
        const result = await fetchRun(runId);
        if ("error" in result && passing(result.error)) continue;
        if (generation.current !== mine) return "stopped";
        const data = apply(result);
        if (data?.status === "running") continue; // the server has not released it yet
        if (data && (data.status === "created" || data.status === "interrupted")) {
          startRef.current();
          return "resumed";
        }
        return "settled";
      }
      return "unreachable";
    } finally {
      if (generation.current === mine) setReconnecting(false);
    }
  }, [runId, apply]);

  const start = useCallback(() => {
    if (stream.current) return;
    setError(null);
    setStreaming(true);
    let ended = false; // the server said the run paused, finished or failed
    const opened = openRunStream(runId, (event: RunEvent) => {
      reconnects.current = 0; // the run moves: a later break is a new hiccup
      if (["done", "review_required", "error"].includes(event.event)) ended = true;
      const now = Date.now(); // outside the updater, which must stay pure
      setSteps((current) => applyEvent(current, event, now));
      if (event.event === "error") setError({ kind: "failed", detail: event.data.message });
    });
    stream.current = opened;
    void opened.done.then(async (outcome) => {
      if (stream.current !== opened) return; // unmounted
      stream.current = null;
      const broken =
        (outcome.kind === "failed" && outcome.status === undefined) ||
        (outcome.kind === "closed" && !ended);
      const next = broken ? await reconnect() : null;
      if (next === "resumed") return; // the new stream keeps `streaming` on
      if (ended) {
        // Reload first: the stored view may still say "interrupted" from a reconnect.
        await settle();
        setStreaming(false);
        return;
      }
      setStreaming(false);
      if (next === "settled") return;
      if (next === "unreachable") setError({ kind: "network" });
      else if (!next && outcome.kind === "failed") {
        setError(errorFromStatus(outcome.status, "stream"));
      }
      await settle();
    });
  }, [runId, settle, reconnect]);

  useEffect(() => {
    startRef.current = start;
  }, [start]);

  useEffect(() => {
    let cancelled = false;
    void fetchRun(runId).then((result) => {
      if (cancelled) return;
      const data = apply(result);
      if (data && (data.status === "created" || data.status === "interrupted")) start();
    });
    return () => {
      cancelled = true;
      cancelReconnect();
      stream.current?.abort(); // leaving the page stops the run (it stays resumable)
      stream.current = null;
    };
  }, [runId, apply, start, cancelReconnect]);

  const stop = useCallback(() => {
    cancelReconnect(); // also ends a reconnect that is waiting
    setReconnecting(false);
    stream.current?.abort();
  }, [cancelReconnect]);
  // A card asks for the stored run (an audio job finished, a review was sent). While a stream is
  // open its events own the timeline: the stored view lags behind them (a running step would
  // turn back into "pending"), so only the rest of the view is taken.
  const reload = useCallback(async () => {
    setError(null);
    const result = await fetchRun(runId);
    if (stream.current && "view" in result) setView(result.view);
    else apply(result);
  }, [runId, apply]);

  // After a failed load ("API unreachable"): load again and start like on first load.
  const retry = useCallback(async () => {
    setError(null);
    const data = apply(await fetchRun(runId));
    if (data && (data.status === "created" || data.status === "interrupted")) start();
  }, [runId, apply, start]);

  const resume = useCallback(() => {
    reconnects.current = 0;
    start();
  }, [start]);

  // While it reconnects the run still counts as running: same badge, Stop still works.
  return {
    view, steps, streaming: streaming || reconnecting, reconnecting, error, stop, resume, reload,
    retry,
  };
}
