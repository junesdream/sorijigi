import { api } from "@/lib/api";
import { audioProblem, type AudioProblem } from "@/lib/audio-errors";
import { UNREACHABLE } from "@/lib/api-problem";

export type AudioResult =
  | { kind: "done" } // the run now has an audio result: reload it
  | { kind: "error"; problem: AudioProblem; reload: boolean };

type Failure = Extract<AudioResult, { kind: "error" }>;

// Multipart upload through the typed client. The generated body type says `file: string`
// (OpenAPI "binary"); the serializer turns the File into real form data.
const asBody = (file: File) => ({
  body: { file: file as unknown as string },
  bodySerializer: (body: { file: string }) => {
    const form = new FormData();
    form.append("file", body.file as unknown as Blob, file.name);
    return form;
  },
});

function failure(response: Response, error: unknown): Failure {
  const problem = audioProblem(
    response.status,
    error as { detail?: string; code?: string } | undefined,
    response.headers.get("retry-after"),
  );
  // 409: the run changed under us (finished, or analysed elsewhere): show its real state.
  return { kind: "error", problem, reload: response.status === 409 };
}

const UNREACHED: Failure = { kind: "error", problem: UNREACHABLE, reload: false };

// AUDIO_MODE=full: similarity with the licensed reference songs.
export async function submitAudio(runId: string, file: File): Promise<AudioResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/audio", {
      params: { path: { run_id: runId } },
      ...asBody(file),
    });
    return data ? { kind: "done" } : failure(response, error);
  } catch {
    return UNREACHED;
  }
}

// AUDIO_MODE=light: duration, format and tags of the file.
export async function submitAudioInfo(runId: string, file: File): Promise<AudioResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/audio-info", {
      params: { path: { run_id: runId } },
      ...asBody(file),
    });
    return data ? { kind: "done" } : failure(response, error);
  } catch {
    return UNREACHED;
  }
}

// AUDIO_MODE=check: starts the audio check job (202). The result is read from the run view and by
// polling the job (lib/use-audio-job.ts), so "done" here only means "the job exists".
export async function submitAudioCheck(runId: string, file: File): Promise<AudioResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/audio-jobs", {
      params: { path: { run_id: runId } },
      ...asBody(file),
    });
    return data ? { kind: "done" } : failure(response, error);
  } catch {
    return UNREACHED;
  }
}
