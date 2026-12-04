// The file picked in the track form, kept in memory (not stored anywhere) so the run page that
// opens next can play it. The server never keeps the audio, and the Map is gone after a reload:
// then the run page shows what was read from the file, without a player.
const picked = new Map<string, { file: File; error?: string }>();

// `error`: why the upload in the form failed (the run exists; the run page lets the person retry).
export function rememberAudio(runId: string, file: File, error?: string) {
  picked.set(runId, { file, error });
}

export function recallAudio(runId: string) {
  return picked.get(runId);
}
