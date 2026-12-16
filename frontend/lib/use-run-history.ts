"use client";

import { useEffect, useState } from "react";

import {
  fetchRunHistory,
  type HistoryProblem,
  type RunListData,
  type RunStatusValue,
} from "@/lib/fetch-run-history";

export const PAGE_SIZE = 20;

type Query = { status: RunStatusValue | null; offset: number };

// State of the /history page: the page of runs for the chosen status and offset. A new query
// (filter or page change) replaces the table once its answer is there; an answer that arrives
// after the query changed again is dropped.
export function useRunHistory() {
  const [query, setQuery] = useState<Query>({ status: null, offset: 0 });
  const [answer, setAnswer] = useState<{ query: Query; page?: RunListData; problem?: HistoryProblem } | null>(null);

  useEffect(() => {
    let cancelled = false;
    void fetchRunHistory(PAGE_SIZE, query.offset, query.status).then((result) => {
      if (cancelled) return;
      setAnswer("problem" in result ? { query, problem: result.problem } : { query, page: result.page });
    });
    return () => {
      cancelled = true;
    };
  }, [query]);

  const loading = answer?.query !== query;
  return {
    status: query.status,
    offset: query.offset,
    page: answer?.page ?? null,
    problem: loading ? null : (answer?.problem ?? null),
    loading,
    setStatus: (status: RunStatusValue | null) => setQuery({ status, offset: 0 }),
    setOffset: (offset: number) => setQuery((q) => ({ ...q, offset })),
    reload: () => setQuery((q) => ({ ...q })),
  };
}
