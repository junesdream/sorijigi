export function formatCost(usd: number | null | undefined): string {
  return usd == null ? "n/a" : `$${usd.toFixed(4)}`;
}

export function formatDuration(seconds: number | null | undefined): string {
  return seconds == null ? "" : `${seconds.toFixed(1)} s`;
}
