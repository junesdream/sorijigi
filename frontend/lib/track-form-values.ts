import type { components } from "@/lib/api-types";
import { PLATFORM_ORDER } from "@/lib/labels";

type Schemas = components["schemas"];
export type TrackInput = Schemas["TrackInput"];

// What the form holds. Field names are the API field names, so a 422 "loc" maps 1:1.
// Differences to TrackInput: nothing is chosen yet ("" for the required ai_tool) and the
// nullable boolean official_download is a three-way choice.
export type OfficialDownload = "yes" | "no" | "unknown";

export type FormValues = {
  title: string;
  artist: string;
  ai_tool: Schemas["AiTool"] | "";
  ai_tool_other_name: string;
  plan_at_generation: Schemas["Plan"];
  official_download: OfficialDownload;
  distributor: Schemas["Distributor"];
  is_remix: boolean;
  ai_parts: Schemas["Part"][];
  human_parts: Schemas["Part"][];
  voice_clone_of_other_person: boolean;
  artist_is_ai_persona: boolean;
  target_platforms: Schemas["Platform"][];
  monetize: boolean;
  notes: string;
};

export const FIELD_NAMES: readonly (keyof FormValues)[] = [
  "title", "artist", "ai_tool", "ai_tool_other_name", "plan_at_generation",
  "official_download", "distributor", "is_remix", "ai_parts", "human_parts", "voice_clone_of_other_person",
  "artist_is_ai_persona", "target_platforms", "monetize", "notes",
];

export const EMPTY_VALUES: FormValues = {
  title: "",
  artist: "",
  ai_tool: "",
  ai_tool_other_name: "",
  plan_at_generation: "unknown",
  official_download: "unknown",
  distributor: "none",
  is_remix: false,
  ai_parts: [],
  human_parts: [],
  voice_clone_of_other_person: false,
  artist_is_ai_persona: false,
  target_platforms: [],
  monetize: false,
  notes: "",
};

// The "Load example" data. The title and artist are made up and the same in every language; the
// notes are a sentence in the page's language, so the caller passes them.
export const exampleValues = (notes: string): FormValues => ({
  title: "Midnight Drive",
  artist: "Nova Lane",
  ai_tool: "suno",
  ai_tool_other_name: "",
  plan_at_generation: "pro",
  official_download: "yes",
  distributor: "none",
  is_remix: false,
  ai_parts: ["composition", "instrumental"],
  human_parts: ["lyrics", "vocals"],
  voice_clone_of_other_person: false,
  artist_is_ai_persona: false,
  target_platforms: [...PLATFORM_ORDER], // all six: the example shows the full report
  monetize: true,
  notes,
});

// True for the example data (what a restored draft may still be): the notes are left out of the
// comparison because they are in the language the example was loaded in.
export function isExampleValues(values: FormValues): boolean {
  const withoutNotes = (v: FormValues) => JSON.stringify({ ...v, notes: "" });
  return withoutNotes(values) === withoutNotes(exampleValues(""));
}

const DOWNLOAD: Record<OfficialDownload, boolean | null> = { yes: true, no: false, unknown: null };

// The request body. An unchosen ai_tool is left out so the backend answers "Field required".
// Fields the API rejects in some combinations are only sent when they apply.
export function toRequest(v: FormValues): Partial<TrackInput> {
  const noAi = v.ai_tool === "none";
  return {
    title: v.title,
    artist: v.artist,
    ai_tool: v.ai_tool || undefined,
    ai_tool_other_name: v.ai_tool === "other" && v.ai_tool_other_name ? v.ai_tool_other_name : null,
    plan_at_generation: v.plan_at_generation,
    official_download: DOWNLOAD[v.official_download],
    // Only the YouTube Music / Content ID check uses it, so it is only sent when that applies.
    distributor: v.target_platforms.includes("youtube_music_cid") ? v.distributor : "none",
    is_remix: v.is_remix,
    ai_parts: noAi ? [] : v.ai_parts,
    human_parts: v.human_parts,
    voice_clone_of_other_person: v.voice_clone_of_other_person,
    artist_is_ai_persona: v.artist_is_ai_persona,
    target_platforms: v.target_platforms,
    monetize: v.monetize,
    notes: v.notes,
  };
}
