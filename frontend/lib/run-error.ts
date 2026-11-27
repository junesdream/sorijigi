// Why a run page cannot show (or keep showing) a run.
export type RunError = {
  kind: "not_found" | "conflict" | "network" | "other";
  message: string;
};

export function errorFromStatus(status: number | undefined, fallback: string): RunError {
  if (status === undefined) return { kind: "network", message: "API unreachable" };
  if (status === 404) return { kind: "not_found", message: "Run not found." };
  if (status === 409) return { kind: "conflict", message: "This run is streaming in another tab." };
  return { kind: "other", message: fallback };
}
