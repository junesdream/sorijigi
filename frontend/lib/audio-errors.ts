import type { components } from "@/lib/api-types";

type AudioCode = components["schemas"]["AudioError"]["code"];
type ErrorBody = { detail?: string; code?: AudioCode | string } | undefined;

// What a person should read for each answer of POST /runs/{id}/audio. Messages with limits that
// are server settings (too short / too long) use the server's own sentence.
export function audioErrorMessage(status: number, body: ErrorBody, retryAfter: string | null) {
  const code = body?.code ?? body?.detail;
  const detail = typeof body?.detail === "string" ? body.detail : "";
  switch (code) {
    case "too_large":
      return "The file is too large. The limit is 20 MB.";
    case "unsupported_format":
      return "This file type is not supported. Please upload a WAV, FLAC or MP3 file.";
    case "too_short":
    case "too_long":
      return detail || "The track length is outside the allowed range.";
    case "unreadable":
      return "The file could not be read. Try another file or export it again.";
    case "run_finished":
      return "This run is already finished, so audio can no longer be added.";
    case "audio_already_analysed":
      return "This run already has an audio analysis.";
    case "audio_busy": {
      const seconds = Number(retryAfter);
      return seconds > 0
        ? `Another track is being analysed. Please try again in ${seconds} seconds.`
        : "Another track is being analysed. Please try again shortly.";
    }
    case "audio_unavailable":
      return "Audio analysis is not available on this server.";
    case "audio_disabled":
      return "Audio analysis is switched off on this server.";
  }
  if (status === 429) return `Too many uploads. ${detail || "Please try again later."}`;
  if (status === 404) return "Run not found.";
  if (status === 401) return "The access code was rejected.";
  return `Unexpected error (HTTP ${status}).`;
}
