import type { components } from "@/lib/api-types";

type Schemas = components["schemas"];

// Record<Enum, string> must list every value of the API enum: a value that is added to or
// removed from the backend schema (after `npm run gen:api`) is a type error here.
export const AI_TOOL_LABELS: Record<Schemas["AiTool"], string> = {
  suno: "Suno",
  udio: "Udio",
  other: "Other AI tool",
  none: "No AI tool",
};

export const PLAN_LABELS: Record<Schemas["Plan"], string> = {
  free: "Free",
  pro: "Pro",
  premier: "Premier",
  unknown: "I don't know",
};

export const DISTRIBUTOR_LABELS: Record<Schemas["Distributor"], string> = {
  none: "None (I upload it myself)",
  amuse: "Amuse",
  other: "Another distributor",
};

export const PART_LABELS: Record<Schemas["Part"], string> = {
  composition: "Composition",
  lyrics: "Lyrics",
  vocals: "Vocals",
  instrumental: "Instrumental",
  mixing_mastering: "Mixing & mastering",
  artwork: "Artwork",
  video: "Video",
};

export const PLATFORM_LABELS: Record<Schemas["Platform"], string> = {
  youtube_channel: "YouTube (channel)",
  youtube_music_cid: "YouTube Music / Content ID",
  spotify: "Spotify",
  apple_music: "Apple Music",
  deezer: "Deezer",
  soundcloud: "SoundCloud",
};

// Short names for chart axes, where the long ones would not fit under a bar.
export const PLATFORM_SHORT_LABELS: Record<Schemas["Platform"], string> = {
  youtube_channel: "YT channel",
  youtube_music_cid: "YT Music",
  spotify: "Spotify",
  apple_music: "Apple",
  deezer: "Deezer",
  soundcloud: "SoundCloud",
};

// The order in which the backend runs the platform checks (PLATFORM_ORDER in
// backend/src/music_rights_agent/graph/routing.py). A TypeScript union cannot be iterated, so the
// order is the key order of PLATFORM_LABELS above, which matches the Platform enum there.
export const PLATFORM_ORDER = Object.keys(PLATFORM_LABELS) as Schemas["Platform"][];

export const VERDICT_LABELS: Record<Schemas["Verdict"], string> = {
  allowed: "Allowed",
  allowed_with_conditions: "Allowed with conditions",
  not_allowed: "Not allowed",
  unclear: "Unclear",
};

export function labelOptions<V extends string>(labels: Record<V, string>) {
  return (Object.keys(labels) as V[]).map((value) => ({ value, label: labels[value] }));
}

type CheckResult = Schemas["CheckResult"];

// "license" is the AI tool's terms; every other check is one platform.
export function checkLabel(check: CheckResult["check"]): string {
  return check === "license" ? "AI tool license" : PLATFORM_LABELS[check];
}

export function checkShortLabel(check: CheckResult["check"]): string {
  return check === "license" ? "AI license" : PLATFORM_SHORT_LABELS[check];
}

export const MONETIZATION_LABELS: Record<CheckResult["monetization"], string> = {
  allowed: "Allowed",
  conditional: "Allowed under conditions",
  not_allowed: "Not allowed",
  unclear: "Unclear",
};

export const REPORT_STATUS_LABELS: Record<Schemas["ReportStatus"], string> = {
  draft: "Draft",
  approved: "Approved",
  edited: "Edited by reviewer",
  rejected: "Rejected",
};

type RunStatus = Schemas["RunStatus"];
type BadgeVariant = "default" | "secondary" | "destructive" | "outline";

const RUN_STATUS_BADGES: Record<RunStatus, { label: string; variant: BadgeVariant }> = {
  created: { label: "Queued", variant: "secondary" },
  running: { label: "Checking…", variant: "default" },
  interrupted: { label: "Stopped", variant: "outline" },
  review_required: { label: "Waiting for review", variant: "secondary" },
  done: { label: "Done", variant: "default" },
  error: { label: "Error", variant: "destructive" },
};

// Every status, in the order of a run's life (the key order above), e.g. for a filter.
export const RUN_STATUS_ORDER = Object.keys(RUN_STATUS_BADGES) as RunStatus[];

// A finished run whose report the reviewer rejected shows as "Rejected".
export function runStatusBadge(status: RunStatus, reportStatus?: Schemas["ReportStatus"]) {
  if (status === "done" && reportStatus === "rejected") {
    return { label: "Rejected", variant: "destructive" as BadgeVariant };
  }
  return RUN_STATUS_BADGES[status];
}

type SnapshotStatus = Schemas["SnapshotCheck"]["status"];

export const SNAPSHOT_STATUS_BADGES: Record<SnapshotStatus, { label: string; variant: BadgeVariant }> = {
  unchanged: { label: "Unchanged", variant: "secondary" },
  changed: { label: "Changed", variant: "default" },
  not_comparable: { label: "Not comparable", variant: "outline" },
  error: { label: "Error", variant: "destructive" },
};

export const TOPIC_LABELS: Record<NonNullable<Schemas["ChangeAssessment"]["topics"]>[number], string> = {
  ai_disclosure: "AI disclosure",
  monetization: "Monetization",
};
