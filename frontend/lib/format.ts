// Same rule as the backend (money.py): two decimals, up to four when two would hide a small
// amount ($2.00, $0.25, $0.004; never "$0.00" for a limit that is not zero).
// An unknown cost shows as a dash: a word ("n/a") would need a translation.
export function formatCost(usd: number | null | undefined): string {
  if (usd == null) return "–";
  const [whole, decimals = ""] = usd.toFixed(4).replace(/0+$/, "").split(".");
  return `$${whole}.${decimals.padEnd(2, "0")}`;
}

export function formatDuration(seconds: number | null | undefined): string {
  return seconds == null ? "" : `${seconds.toFixed(1)} s`;
}

// "2026-12-02T13:58:40Z" -> "2026-12-02 13:58 UTC" (the API sends UTC).
export function formatTimestamp(value: string | null | undefined): string {
  return value ? `${value.slice(0, 16).replace("T", " ")} UTC` : "";
}

// 185.4 -> "3:05" (length of a track).
export function formatTrackLength(seconds: number): string {
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
