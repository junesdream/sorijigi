export function formatCost(usd: number | null | undefined): string {
  return usd == null ? "n/a" : `$${usd.toFixed(4)}`;
}

export function formatDuration(seconds: number | null | undefined): string {
  return seconds == null ? "" : `${seconds.toFixed(1)} s`;
}

// "2026-12-02T13:58:40Z" -> "2026-12-02 13:58 UTC" (the API sends UTC).
export function formatTimestamp(value: string | null | undefined): string {
  return value ? `${value.slice(0, 16).replace("T", " ")} UTC` : "";
}
