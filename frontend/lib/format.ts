// Same rule as the backend (money.py): two decimals, up to four when two would hide a small
// amount ($2.00, $0.25, $0.004; never "$0.00" for a limit that is not zero).
export function formatCost(usd: number | null | undefined): string {
  if (usd == null) return "n/a";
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
