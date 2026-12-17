"use client";

import { useTranslations } from "next-intl";
import { useCallback, useRef, useState } from "react";

import {
  approveTracks, findCleanTracks, type BulkFailure, type CleanTrack,
} from "@/lib/bulk-approve";
import type { CatalogTrackData } from "@/lib/fetch-catalog";

export type BulkState =
  | { phase: "idle" }
  | { phase: "checking" } // reading the draft reports
  | { phase: "none"; waiting: number } // nothing qualifies
  | { phase: "confirm"; clean: CleanTrack[]; others: number }
  | { phase: "approving"; done: number; total: number }
  | { phase: "result"; approved: number; failures: BulkFailure[]; stopped: boolean };

// "Approve all clean tracks": look at the draft reports, ask for a confirmation with the number,
// then approve one track after another. `onDone` reloads the catalog.
export function useBulkApprove(tracks: CatalogTrackData[], onDone: () => void) {
  const t = useTranslations("catalog.bulk");
  const [state, setState] = useState<BulkState>({ phase: "idle" });
  const busy = useRef(false);

  const start = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setState({ phase: "checking" });
    try {
      const { clean, waiting } = await findCleanTracks(tracks);
      setState(
        clean.length === 0
          ? { phase: "none", waiting }
          : { phase: "confirm", clean, others: waiting - clean.length },
      );
    } finally {
      busy.current = false;
    }
  }, [tracks]);

  const confirm = useCallback(async () => {
    if (busy.current || state.phase !== "confirm") return;
    busy.current = true;
    const { clean } = state;
    setState({ phase: "approving", done: 0, total: clean.length });
    try {
      const outcome = await approveTracks(clean, t("comment"), (done) =>
        setState({ phase: "approving", done, total: clean.length }),
      );
      setState({ phase: "result", ...outcome });
      onDone();
    } finally {
      busy.current = false;
    }
  }, [state, onDone, t]);

  const dismiss = useCallback(() => setState({ phase: "idle" }), []);

  return { state, start, confirm, dismiss };
}
