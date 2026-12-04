"use client";

import { useCallback, useMemo, useSyncExternalStore } from "react";

// Ticks of a to-do checklist, kept in this browser (localStorage) per run and check, so they
// survive going to the next check and back. Storage can be blocked: then ticks live only until
// the page reloads (never an error). The snapshot is the raw JSON string, which keeps it stable.
const listeners = new Set<() => void>();
const memory = new Map<string, string>(); // fallback when localStorage is not available

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

function read(key: string): string {
  try {
    return window.localStorage.getItem(key) ?? "";
  } catch {
    return memory.get(key) ?? "";
  }
}

function write(key: string, value: string) {
  memory.set(key, value);
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // blocked storage: the in-memory copy is enough
  }
  listeners.forEach((listener) => listener());
}

function parse(raw: string): string[] {
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value) ? value.filter((item) => typeof item === "string") : [];
  } catch {
    return [];
  }
}

export function useChecklist(key: string) {
  const raw = useSyncExternalStore(subscribe, () => read(key), () => "");
  const done = useMemo(() => new Set(parse(raw)), [raw]);
  const toggle = useCallback(
    (item: string) => {
      const next = new Set(parse(read(key)));
      if (!next.delete(item)) next.add(item);
      write(key, JSON.stringify([...next]));
    },
    [key],
  );
  return { done, toggle };
}
