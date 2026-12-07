import {
  AI_TOOL_LABELS, DISTRIBUTOR_LABELS, PART_LABELS, PLAN_LABELS, PLATFORM_LABELS,
} from "@/lib/labels";
import { clearDraft, readDraft, writeDraft } from "@/lib/session-draft";
import { EMPTY_VALUES, type FormValues } from "@/lib/track-form-values";

const KEY = "track-draft";

// The audio file cannot be kept in a draft (a file is too big for sessionStorage and the browser
// does not let a page fill a file input), so only what is needed to ask for it again is kept.
export type AudioMeta = { name: string; size: number };
export type TrackDraft = { values: FormValues; audio: AudioMeta | null };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const text = (value: unknown, fallback: string) => (typeof value === "string" ? value : fallback);
const flag = (value: unknown, fallback: boolean) => (typeof value === "boolean" ? value : fallback);

// One of the allowed values, else the fallback (a stored value may come from an older version).
function oneOf<V extends string>(value: unknown, allowed: readonly string[], fallback: V): V {
  return typeof value === "string" && allowed.includes(value) ? (value as V) : fallback;
}

function listOf<V extends string>(value: unknown, allowed: readonly string[]): V[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is V => typeof item === "string" && allowed.includes(item));
}

// Whatever is in storage becomes a complete, valid FormValues (unknown or wrong fields fall
// back to the empty form), so a stale or edited draft cannot break the form.
function toValues(raw: Record<string, unknown>): FormValues {
  const e = EMPTY_VALUES;
  return {
    title: text(raw.title, e.title),
    artist: text(raw.artist, e.artist),
    ai_tool: oneOf(raw.ai_tool, Object.keys(AI_TOOL_LABELS), e.ai_tool),
    ai_tool_other_name: text(raw.ai_tool_other_name, e.ai_tool_other_name),
    plan_at_generation: oneOf(raw.plan_at_generation, Object.keys(PLAN_LABELS), e.plan_at_generation),
    official_download: oneOf(raw.official_download, ["yes", "no", "unknown"], e.official_download),
    distributor: oneOf(raw.distributor, Object.keys(DISTRIBUTOR_LABELS), e.distributor),
    is_remix: flag(raw.is_remix, e.is_remix),
    ai_parts: listOf(raw.ai_parts, Object.keys(PART_LABELS)),
    human_parts: listOf(raw.human_parts, Object.keys(PART_LABELS)),
    voice_clone_of_other_person: flag(raw.voice_clone_of_other_person, e.voice_clone_of_other_person),
    artist_is_ai_persona: flag(raw.artist_is_ai_persona, e.artist_is_ai_persona),
    target_platforms: listOf(raw.target_platforms, Object.keys(PLATFORM_LABELS)),
    monetize: flag(raw.monetize, e.monetize),
    notes: text(raw.notes, e.notes),
  };
}

function toAudio(raw: unknown): AudioMeta | null {
  if (!isRecord(raw) || typeof raw.name !== "string" || typeof raw.size !== "number") return null;
  return { name: raw.name, size: raw.size };
}

export function parseTrackDraft(raw: unknown): TrackDraft | null {
  if (!isRecord(raw) || !isRecord(raw.values)) return null;
  return { values: toValues(raw.values), audio: toAudio(raw.audio) };
}

export function loadTrackDraft(): TrackDraft | null {
  return parseTrackDraft(readDraft(KEY));
}

// An untouched form is no draft: the key is removed instead of storing the empty form.
export function saveTrackDraft(values: FormValues, audio: AudioMeta | null): void {
  const untouched = JSON.stringify(values) === JSON.stringify(EMPTY_VALUES) && !audio;
  if (untouched) clearDraft(KEY);
  else writeDraft(KEY, { values, audio });
}

export function clearTrackDraft(): void {
  clearDraft(KEY);
}
