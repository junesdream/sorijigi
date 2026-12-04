import type { components } from "@/lib/api-types";

type Verdict = components["schemas"]["Verdict"];

// Verdicts use the status colours: green = allowed, yellow = conditions, red = not allowed,
// grey = unclear. Border, tint and text colour of a badge or tile.
export const VERDICT_TONES: Record<Verdict, string> = {
  allowed: "border-neon-green/60 bg-neon-green/15 text-neon-green",
  allowed_with_conditions: "border-neon-yellow/60 bg-neon-yellow/15 text-neon-yellow",
  not_allowed: "border-destructive/60 bg-destructive/15 text-destructive",
  unclear: "border-border bg-muted text-muted-foreground",
};
