"use client";

import { useCallback, useEffect, useState } from "react";

import { fetchRun, type LoadResult } from "@/lib/fetch-run";

// The stored run (GET /runs/{id}) for pages that only read it (no stream, nothing is started).
// State is only set after an await; retry loads again after "API unreachable".
export function useRunView(runId: string) {
  const [result, setResult] = useState<LoadResult | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void fetchRun(runId).then((loaded) => {
      if (!cancelled) setResult(loaded);
    });
    return () => {
      cancelled = true;
    };
  }, [runId, attempt]);

  const retry = useCallback(() => {
    setResult(null);
    setAttempt((count) => count + 1);
  }, []);

  return {
    view: result && "view" in result ? result.view : null,
    error: result && "error" in result ? result.error : null,
    retry,
  };
}
