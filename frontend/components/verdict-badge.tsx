import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api-types";
import { VERDICT_LABELS } from "@/lib/labels";

type Verdict = components["schemas"]["Verdict"];

const VARIANTS: Record<Verdict, "default" | "secondary" | "destructive" | "outline"> = {
  allowed: "default",
  allowed_with_conditions: "secondary",
  not_allowed: "destructive",
  unclear: "outline",
};

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return <Badge variant={VARIANTS[verdict]}>{VERDICT_LABELS[verdict]}</Badge>;
}
