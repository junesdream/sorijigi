"use client";

import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api-types";
import { useLabels } from "@/lib/use-labels";
import { VERDICT_TONES } from "@/lib/verdict-tones";

type Verdict = components["schemas"]["Verdict"];

const VARIANTS: Record<Verdict, "default" | "secondary" | "destructive" | "outline"> = {
  allowed: "outline",
  allowed_with_conditions: "outline",
  not_allowed: "destructive",
  unclear: "outline",
};

// Green and yellow come from the shared verdict tones; red is the destructive badge, unclear
// stays the plain outline.
const TONES: Partial<Record<Verdict, string>> = {
  allowed: VERDICT_TONES.allowed,
  allowed_with_conditions: VERDICT_TONES.allowed_with_conditions,
};

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const labels = useLabels();
  return (
    <Badge variant={VARIANTS[verdict]} className={TONES[verdict]}>
      {labels.verdict(verdict)}
    </Badge>
  );
}
