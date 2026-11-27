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

export function labelOptions<V extends string>(labels: Record<V, string>) {
  return (Object.keys(labels) as V[]).map((value) => ({ value, label: labels[value] }));
}
