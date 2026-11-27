import { fetchEventSource } from "@microsoft/fetch-event-source";

import { getAccessCode, rejectAccessCode } from "@/lib/access-code";
import { ACCESS_CODE_HEADER, API_URL } from "@/lib/api";
import type { components } from "@/lib/api-types";

type Events = components["schemas"]["RunStreamEvents"];

// Every event of GET /runs/{id}/stream: its name and the generated type of its data.
export type RunEvent = { [K in keyof Events]: { event: K; data: Events[K] } }[keyof Events];

// Exhaustive on purpose: a new event in the backend schema is a type error here.
const EVENT_NAMES: Record<keyof Events, true> = {
  node_started: true,
  node_finished: true,
  review_required: true,
  done: true,
  error: true,
};

export type StreamOutcome =
  | { kind: "closed" } // the server ended the stream
  | { kind: "aborted" } // we stopped it
  | { kind: "failed"; message: string; status?: number }; // no status = network error

class StreamClosed extends Error {}
class StreamFailed extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

function httpMessage(status: number): string {
  if (status === 401) return "The access code was rejected.";
  if (status === 404) return "Unknown run.";
  if (status === 409) return "This run is already streaming (another tab or request).";
  return `The stream could not be opened (HTTP ${status}).`;
}

// One stream of one run. Never retries on its own: a closed or broken stream ends here and the
// caller decides (Resume). That keeps it to exactly one open stream per run.
export function openRunStream(runId: string, onEvent: (event: RunEvent) => void) {
  const controller = new AbortController();
  const headers: Record<string, string> = {};
  const code = getAccessCode();
  if (code) headers[ACCESS_CODE_HEADER] = code;

  const done: Promise<StreamOutcome> = fetchEventSource(`${API_URL}/runs/${runId}/stream`, {
    headers,
    signal: controller.signal,
    openWhenHidden: true, // keep streaming in a background tab
    async onopen(response) {
      if (response.ok && response.headers.get("content-type")?.startsWith("text/event-stream")) {
        return;
      }
      if (response.status === 401) rejectAccessCode();
      throw new StreamFailed(httpMessage(response.status), response.status);
    },
    onmessage(message) {
      if (message.event in EVENT_NAMES) {
        onEvent({ event: message.event, data: JSON.parse(message.data) } as RunEvent);
      }
    },
    onclose() {
      throw new StreamClosed(); // without this the library would reconnect
    },
    onerror(error) {
      throw error; // without this the library would retry
    },
  }).then(
    (): StreamOutcome => ({ kind: "aborted" }), // the library resolves when aborted
    (error: unknown): StreamOutcome => {
      if (error instanceof StreamClosed) return { kind: "closed" };
      if (error instanceof StreamFailed) {
        return { kind: "failed", message: error.message, status: error.status };
      }
      return { kind: "failed", message: "API unreachable" };
    },
  );

  return { abort: () => controller.abort(), done };
}
