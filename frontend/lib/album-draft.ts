import {
  emptyAlbum, MAX_ALBUM_TRACKS, newTrack, NO_TICKS, sameAlbum, type AlbumPart, type AlbumTrack,
  type AlbumValues,
} from "@/lib/album-values";
import {
  AI_TOOL_LABELS, DISTRIBUTOR_LABELS, PLAN_LABELS, PLATFORM_LABELS,
} from "@/lib/labels";
import { clearDraft, readDraft, writeDraft } from "@/lib/session-draft";

const KEY = "album-draft";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const text = (value: unknown, fallback: string) => (typeof value === "string" ? value : fallback);

function oneOf<V extends string>(value: unknown, allowed: readonly string[], fallback: V): V {
  return typeof value === "string" && allowed.includes(value) ? (value as V) : fallback;
}

function toTrack(raw: unknown, id: number): AlbumTrack {
  const r = isRecord(raw) ? raw : {};
  const ticks = isRecord(r.ai) ? r.ai : {};
  const ai = { ...NO_TICKS };
  for (const key of Object.keys(NO_TICKS) as AlbumPart[]) ai[key] = ticks[key] === true;
  // an older draft had one tick "music" for both
  if (ticks.music === true) ai.composition = ai.instrumental = true;
  return newTrack(id, {
    title: text(r.title, ""),
    ai,
    tool: oneOf<AlbumTrack["tool"]>(r.tool, Object.keys(AI_TOOL_LABELS), ""),
    tool_other_name: text(r.tool_other_name, ""),
    plan: oneOf<AlbumTrack["plan"]>(r.plan, Object.keys(PLAN_LABELS), ""),
    voice_clone: r.voice_clone === true,
  });
}

// Whatever is in storage becomes a complete, valid AlbumValues (unknown or wrong fields fall back
// to the empty album), so a stale or edited draft cannot break the form.
export function parseAlbumDraft(raw: unknown): AlbumValues | null {
  if (!isRecord(raw)) return null;
  const e = emptyAlbum();
  const tracks = Array.isArray(raw.tracks) ? raw.tracks.slice(0, MAX_ALBUM_TRACKS) : [];
  const platforms = Array.isArray(raw.target_platforms) ? raw.target_platforms : [];
  return {
    artist: text(raw.artist, e.artist),
    artist_is_ai_persona: raw.artist_is_ai_persona === true,
    ai_tool: oneOf<AlbumValues["ai_tool"]>(raw.ai_tool, Object.keys(AI_TOOL_LABELS), e.ai_tool),
    ai_tool_other_name: text(raw.ai_tool_other_name, e.ai_tool_other_name),
    plan_at_generation: oneOf<AlbumValues["plan_at_generation"]>(
      raw.plan_at_generation, Object.keys(PLAN_LABELS), "unknown",
    ),
    official_download: oneOf<AlbumValues["official_download"]>(
      raw.official_download, ["yes", "no", "unknown"], "unknown",
    ),
    distributor: oneOf<AlbumValues["distributor"]>(
      raw.distributor, Object.keys(DISTRIBUTOR_LABELS), "none",
    ),
    target_platforms: Object.keys(PLATFORM_LABELS).filter((p) => platforms.includes(p)) as
      AlbumValues["target_platforms"],
    monetize: raw.monetize === true,
    tracks: tracks.length ? tracks.map((t, i) => toTrack(t, i + 1)) : e.tracks,
  };
}

export function loadAlbumDraft(): AlbumValues | null {
  return parseAlbumDraft(readDraft(KEY));
}

// An untouched form is no draft: the key is removed instead of storing the empty album.
export function saveAlbumDraft(values: AlbumValues): void {
  if (sameAlbum(values, emptyAlbum())) clearDraft(KEY);
  else writeDraft(KEY, values);
}

export function clearAlbumDraft(): void {
  clearDraft(KEY);
}
