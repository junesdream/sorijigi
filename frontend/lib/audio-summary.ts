import type { StageId, StageResult } from "@/components/audio/audio-stage";
import type { AudioJob } from "@/lib/use-audio-job";

// The one line on top of the audio card: what the whole job found, as data (the card turns it
// into text). Only "high" and "medium" hints make the line; weak ones are only counted, since a
// weak match is often chance. The details below the line keep every hint of every stage.
export type Band = "high" | "medium" | "low";

export type Strongest = { band: Band; title: string; artist: string | null; stage: StageId };

export type AudioSummary =
  | { kind: "active"; done: number; total: number }
  | { kind: "failed" }
  | { kind: "match"; hit: Strongest; flagged: boolean }
  | { kind: "recognized"; title: string; artist: string; flagged: boolean }
  | { kind: "weak"; count: number; checks: number; flagged: boolean }
  | { kind: "nothing"; checks: number; flagged: boolean };

const RANK: Record<Band, number> = { high: 3, medium: 2, low: 1 };
// The order of the checks when two hints are as strong: an exact recording before a passage,
// a passage before a part of a stem, harmony and finally style.
const STAGE_ORDER: StageId[] = ["A", "A2", "B", "C", "D", "G", "F"];

function hitsOf(stage: StageResult): Strongest[] {
  if (stage.status !== "done") return [];
  const of = (band: Band | null | undefined, title: string, artist: string | null) =>
    band ? [{ band, title, artist, stage: stage.stage }] : [];
  switch (stage.stage) {
    case "A":
      return (stage.recordings ?? []).flatMap((h) => of(h.band, h.title ?? "", h.artist ?? null));
    case "B":
      return (stage.hints ?? []).flatMap((h) => of(h.band, h.reference.title, h.reference.artist));
    case "C":
      return (stage.stems ?? []).flatMap((part) => [
        ...(part.landmark ?? []).flatMap((h) => of(h.band, h.reference.title, h.reference.artist)),
        ...(part.style?.hits ?? []).flatMap((h) => of(h.band, h.title, h.artist)),
      ]);
    case "D":
      return (stage.hints ?? []).flatMap((h) => of(h.band, h.reference.title, h.reference.artist));
    case "G":
      return (stage.similarity?.hits ?? []).flatMap((h) => of(h.band, h.title, h.artist));
    default:
      return []; // F says something about the track; A2's names have no band (not measured)
  }
}

export function summarize(job: AudioJob): AudioSummary {
  const stages = job.stages ?? [];
  if (job.status === "queued" || job.status === "running") {
    return { kind: "active", done: stages.length, total: job.expected_stages.length };
  }
  if (job.status === "failed") return { kind: "failed" };
  const flagged = stages.some((s) => s.stage === "F" && s.status === "done" && !!s.flagged);
  const checks = stages.filter((s) => s.status === "done" && s.stage !== "F").length;
  const hits = stages.flatMap(hitsOf).sort((a, b) =>
    RANK[b.band] - RANK[a.band] || STAGE_ORDER.indexOf(a.stage) - STAGE_ORDER.indexOf(b.stage));
  const best = hits[0];
  if (best?.band === "high") return { kind: "match", hit: best, flagged };
  // A recognition service (A2) naming a released recording comes before a possible match: it has
  // no band, but it is a statement about this very recording.
  const named = stages.find((s) => s.stage === "A2" && s.status === "done");
  const first = named?.stage === "A2" ? named.recordings?.[0] : undefined;
  if (first) return { kind: "recognized", title: first.title, artist: first.artist, flagged };
  if (best && best.band !== "low") return { kind: "match", hit: best, flagged };
  if (best) return { kind: "weak", count: hits.length, checks, flagged };
  return { kind: "nothing", checks, flagged };
}
