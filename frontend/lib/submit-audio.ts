import { api } from "@/lib/api";
import { audioErrorMessage } from "@/lib/audio-errors";

export type AudioResult =
  | { kind: "done" } // the run now has an audio analysis: reload it
  | { kind: "error"; message: string; reload: boolean };

// Multipart upload through the typed client. The generated body type says `file: string`
// (OpenAPI "binary"); the serializer turns the File into real form data.
export async function submitAudio(runId: string, file: File): Promise<AudioResult> {
  try {
    const { data, error, response } = await api.POST("/runs/{run_id}/audio", {
      params: { path: { run_id: runId } },
      body: { file: file as unknown as string },
      bodySerializer: (body) => {
        const form = new FormData();
        form.append("file", body.file as unknown as Blob, file.name);
        return form;
      },
    });
    if (data) return { kind: "done" };
    const message = audioErrorMessage(
      response.status,
      error as { detail?: string; code?: string } | undefined,
      response.headers.get("retry-after"),
    );
    // 409: the run changed under us (finished, or analysed elsewhere): show its real state.
    return { kind: "error", message, reload: response.status === 409 };
  } catch {
    return { kind: "error", message: "API unreachable", reload: false };
  }
}
