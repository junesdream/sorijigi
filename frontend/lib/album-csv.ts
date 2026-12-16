import { ALBUM_PARTS, type AlbumTrack, type AlbumValues } from "@/lib/album-values";
import type { OfficialDownload } from "@/lib/track-form-values";

// The album form builds the same CSV a person could upload (docs/design/catalog.md), so the
// server, its validation and `POST /catalogs` stay as they are. One column per TrackInput field
// that the form sets; an empty cell means "not given".
const COLUMNS = [
  "title", "artist", "ai_tool", "ai_tool_other_name", "plan_at_generation", "official_download",
  "distributor", "ai_parts", "human_parts", "voice_clone_of_other_person", "artist_is_ai_persona",
  "target_platforms", "monetize",
] as const;

const DOWNLOAD: Record<OfficialDownload, string> = { yes: "true", no: "false", unknown: "" };

function cell(value: string): string {
  return /[",;\r\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
}

// What one track is sent as. A track with no tick used no AI: it is a fully human track, so it
// is sent without a tool (the tool and plan of the album do not apply to it).
export function trackFields(album: AlbumValues, track: AlbumTrack) {
  const ai = ALBUM_PARTS.filter((p) => track.ai[p.key]).flatMap((p) => p.parts);
  const human = ALBUM_PARTS.filter((p) => !track.ai[p.key]).flatMap((p) => p.parts);
  const usesAi = ai.length > 0;
  const ownTool = track.tool !== "";
  const tool = usesAi ? (ownTool ? track.tool : album.ai_tool) : "none";
  const otherName = ownTool ? track.tool_other_name : album.ai_tool_other_name;
  return {
    ai,
    human,
    usesAi,
    tool,
    otherName: tool === "other" ? otherName.trim() : "",
    plan: usesAi ? track.plan || album.plan_at_generation : "unknown",
    download: usesAi ? DOWNLOAD[album.official_download] : "",
  };
}

export function albumToCsv(album: AlbumValues): string {
  const distributor = album.target_platforms.includes("youtube_music_cid")
    ? album.distributor
    : "none"; // only the YouTube Music / Content ID check uses it
  const rows = album.tracks.map((track) => {
    const f = trackFields(album, track);
    const row: Record<(typeof COLUMNS)[number], string> = {
      title: track.title.trim(),
      artist: album.artist.trim(),
      ai_tool: f.tool,
      ai_tool_other_name: f.otherName,
      plan_at_generation: f.plan,
      official_download: f.download,
      distributor,
      ai_parts: f.ai.join("|"),
      human_parts: f.human.join("|"),
      voice_clone_of_other_person: String(track.voice_clone),
      artist_is_ai_persona: String(album.artist_is_ai_persona),
      target_platforms: album.target_platforms.join("|"),
      monetize: String(album.monetize),
    };
    return COLUMNS.map((c) => cell(row[c])).join(",");
  });
  return [COLUMNS.join(","), ...rows].join("\n") + "\n";
}

// A problem is a code, not a sentence: the form turns it into text in the page's language
// (messages catalog.album.errors.<code>).
export type AlbumErrorCode =
  | "artistRequired" | "aiToolRequired" | "platformRequired" | "titleRequired" | "aiWithoutTool"
  | "toolNameRequired";

export type AlbumErrors = {
  artist?: AlbumErrorCode;
  ai_tool?: AlbumErrorCode;
  target_platforms?: AlbumErrorCode;
  tracks: Record<number, AlbumErrorCode>; // by track id: one problem per track
};

// Only what the person can fix before sending; the server still validates the whole file.
export function validateAlbum(album: AlbumValues): AlbumErrors {
  const errors: AlbumErrors = { tracks: {} };
  if (!album.artist.trim()) errors.artist = "artistRequired";
  if (album.ai_tool === "") errors.ai_tool = "aiToolRequired";
  if (album.target_platforms.length === 0) errors.target_platforms = "platformRequired";
  for (const track of album.tracks) {
    const f = trackFields(album, track);
    if (!track.title.trim()) errors.tracks[track.id] = "titleRequired";
    else if (f.usesAi && (f.tool === "" || f.tool === "none")) {
      errors.tracks[track.id] = "aiWithoutTool";
    } else if (f.tool === "other" && !f.otherName) errors.tracks[track.id] = "toolNameRequired";
  }
  return errors;
}

export function hasErrors(errors: AlbumErrors): boolean {
  return !!(errors.artist || errors.ai_tool || errors.target_platforms ||
    Object.keys(errors.tracks).length);
}
