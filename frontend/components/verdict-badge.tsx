import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api-types";
import { VERDICT_LABELS } from "@/lib/labels";

type Verdict = components["schemas"]["Verdict"];

const VARIANTS: Record<Verdict, "default" | "secondary" | "destructive" | "outline"> = {
  allowed: "outline",
  allowed_with_conditions: "outline",
  not_allowed: "destructive",
  unclear: "outline",
};

// Verdicts use the status colours: green = allowed, yellow = conditions, red = not allowed.
const TONES: Partial<Record<Verdict, string>> = {
  allowed: "border-neon-green/60 bg-neon-green/15 text-neon-green",
  allowed_with_conditions: "border-neon-yellow/60 bg-neon-yellow/15 text-neon-yellow",
};

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return (
    <Badge variant={VARIANTS[verdict]} className={TONES[verdict]}>
      {VERDICT_LABELS[verdict]}
    </Badge>
  );
}
