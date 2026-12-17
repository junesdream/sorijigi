import type { components } from "@/lib/api-types";

// Language-free values and badge variants. The texts for them live in
// messages/<locale>/labels.json and are read with `useLabels()` (lib/use-labels.ts).
type Schemas = components["schemas"];
type Platform = Schemas["Platform"];
type RunStatus = Schemas["RunStatus"];
type SnapshotStatus = Schemas["SnapshotCheck"]["status"];
type BadgeVariant = "default" | "secondary" | "destructive" | "outline";

// Record<Enum, true> must list every value of the API enum: a value that is added to or removed
// from the backend schema (after `npm run gen:api`) is a type error here.
const keys = <V extends string>(record: Record<V, true>) => Object.keys(record) as V[];

export const AI_TOOL_VALUES = keys<Schemas["AiTool"]>({
  suno: true,
  udio: true,
  other: true,
  none: true,
});

export const PLAN_VALUES = keys<Schemas["Plan"]>({
  free: true,
  pro: true,
  premier: true,
  unknown: true,
});

export const DISTRIBUTOR_VALUES = keys<Schemas["Distributor"]>({
  none: true,
  amuse: true,
  other: true,
});

export const PART_VALUES = keys<Schemas["Part"]>({
  composition: true,
  lyrics: true,
  vocals: true,
  instrumental: true,
  mixing_mastering: true,
  artwork: true,
  video: true,
});

// The order in which the backend runs the platform checks (PLATFORM_ORDER in
// backend/src/music_rights_agent/graph/routing.py). A TypeScript union cannot be iterated, so the
// order is the key order below, which matches the Platform enum there.
export const PLATFORM_ORDER: Platform[] = keys<Platform>({
  youtube_channel: true,
  youtube_music_cid: true,
  spotify: true,
  apple_music: true,
  deezer: true,
  soundcloud: true,
});

export const VERDICT_VALUES = keys<Schemas["Verdict"]>({
  allowed: true,
  allowed_with_conditions: true,
  not_allowed: true,
  unclear: true,
});

// Every status, in the order of a run's life (the key order), e.g. for a filter.
export const RUN_STATUS_ORDER = keys<RunStatus>({
  created: true,
  running: true,
  interrupted: true,
  review_required: true,
  done: true,
  error: true,
});

// A finished run whose report the reviewer rejected shows as "rejected".
export const RUN_STATUS_VARIANTS: Record<RunStatus | "rejected", BadgeVariant> = {
  created: "secondary",
  running: "default",
  interrupted: "outline",
  review_required: "secondary",
  done: "default",
  error: "destructive",
  rejected: "destructive",
};

export const SNAPSHOT_STATUS_VARIANTS: Record<SnapshotStatus, BadgeVariant> = {
  unchanged: "secondary",
  changed: "default",
  not_comparable: "outline",
  error: "destructive",
};
