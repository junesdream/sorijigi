import type { components } from "@/lib/api-types";
import type { OfficialDownload } from "@/lib/track-form-values";

type Schemas = components["schemas"];

// The server takes at most 20 tracks per catalog (docs/design/catalog.md); the form stops there
// to save a round trip, the server still decides.
export const MAX_ALBUM_TRACKS = 20;

// The ticks of a track. A tick means "made with AI", no tick means "human". Each one is an API
// part (mastering is `mixing_mastering`), as on the home form.
export type AlbumPart =
  | "composition" | "instrumental" | "vocals" | "lyrics" | "mastering" | "artwork";

export const ALBUM_PARTS: { key: AlbumPart; label: string; parts: Schemas["Part"][] }[] = [
  { key: "composition", label: "Composition", parts: ["composition"] },
  { key: "instrumental", label: "Instrumental", parts: ["instrumental"] },
  { key: "vocals", label: "Vocals", parts: ["vocals"] },
  { key: "lyrics", label: "Lyrics", parts: ["lyrics"] },
  { key: "mastering", label: "Mastering", parts: ["mixing_mastering"] },
  { key: "artwork", label: "Artwork", parts: ["artwork"] },
];

export type AlbumTrack = {
  id: number; // only a key for the list, never sent
  title: string;
  ai: Record<AlbumPart, boolean>;
  // "" = the same as the album; otherwise this track used another tool or plan
  tool: Schemas["AiTool"] | "";
  tool_other_name: string;
  plan: Schemas["Plan"] | "";
  voice_clone: boolean; // a voice on this track is cloned from a real person
};

// What the form holds. The album-wide fields are the ones every track of a release shares; a
// track only differs by its title, its ticks, whether a voice is cloned and, if needed, its own
// tool and plan.
export type AlbumValues = {
  artist: string;
  artist_is_ai_persona: boolean;
  ai_tool: Schemas["AiTool"] | "";
  ai_tool_other_name: string;
  plan_at_generation: Schemas["Plan"];
  official_download: OfficialDownload;
  distributor: Schemas["Distributor"];
  target_platforms: Schemas["Platform"][];
  monetize: boolean;
  tracks: AlbumTrack[];
};

export const NO_TICKS: Record<AlbumPart, boolean> = {
  composition: false, instrumental: false, vocals: false, lyrics: false, mastering: false,
  artwork: false,
};

export function newTrack(id: number, patch: Partial<AlbumTrack> = {}): AlbumTrack {
  return {
    id, title: "", ai: { ...NO_TICKS }, tool: "", tool_other_name: "", plan: "",
    voice_clone: false, ...patch,
  };
}

export function emptyAlbum(): AlbumValues {
  return {
    artist: "",
    artist_is_ai_persona: false,
    ai_tool: "",
    ai_tool_other_name: "",
    plan_at_generation: "unknown",
    official_download: "unknown",
    distributor: "none",
    target_platforms: [],
    monetize: false,
    tracks: [newTrack(1)],
  };
}

// Made-up data for "Load example album": the same three tracks as the example CSV.
export function exampleAlbum(): AlbumValues {
  return {
    artist: "Nova Lane",
    artist_is_ai_persona: false,
    ai_tool: "suno",
    ai_tool_other_name: "",
    plan_at_generation: "pro",
    official_download: "yes",
    distributor: "none",
    target_platforms: ["youtube_channel", "spotify"],
    monetize: true,
    tracks: [
      newTrack(1, {
        title: "Midnight Drive",
        ai: { ...NO_TICKS, composition: true, instrumental: true },
      }),
      newTrack(2, {
        title: "Glass Rain",
        ai: { ...NO_TICKS, composition: true, instrumental: true, vocals: true },
        tool: "udio",
        plan: "free",
      }),
      newTrack(3, { title: "Paper Boats" }),
    ],
  };
}

// The ids only keep the list stable; two albums are the same when everything else is.
export function sameAlbum(a: AlbumValues, b: AlbumValues): boolean {
  const strip = (v: AlbumValues) =>
    JSON.stringify({
      ...v,
      tracks: v.tracks.map((t) => [
        t.title, t.ai, t.tool, t.tool_other_name, t.plan, t.voice_clone,
      ]),
    });
  return strip(a) === strip(b);
}
