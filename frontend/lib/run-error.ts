// Why a run page cannot show (or keep showing) a run, as data: the component turns it into text
// in the page's language (`useRunErrorText`). `detail` is the server's own English message and is
// only shown behind a translated sentence.
export type RunError =
  | { kind: "not_found" }
  | { kind: "conflict" }
  | { kind: "network" }
  | { kind: "other"; source: "load" | "stream"; status: number }
  | { kind: "failed"; detail: string };

// `source`: GET /runs/{id} ("load") or the event stream ("stream"); no status = network error.
export function errorFromStatus(
  status: number | undefined, source: "load" | "stream",
): RunError {
  if (status === undefined) return { kind: "network" };
  if (status === 404) return { kind: "not_found" };
  if (status === 409) return { kind: "conflict" };
  return { kind: "other", source, status };
}
