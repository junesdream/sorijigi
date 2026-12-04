import { BadgeDollarSign, Ban, CircleAlert, CircleHelp } from "lucide-react";
import type { ComponentType } from "react";

import type { components } from "@/lib/api-types";
import { MONETIZATION_LABELS } from "@/lib/labels";

type Monetization = components["schemas"]["CheckResult"]["monetization"];

// One shape per answer, so the colour is not the only difference.
const ICONS: Record<Monetization, { Icon: ComponentType<{ className?: string }>; tone: string }> = {
  allowed: { Icon: BadgeDollarSign, tone: "text-neon-green" },
  conditional: { Icon: CircleAlert, tone: "text-neon-yellow" },
  not_allowed: { Icon: Ban, tone: "text-destructive" },
  unclear: { Icon: CircleHelp, tone: "text-muted-foreground" },
};

export function MonetizationIcon({ monetization }: { monetization: Monetization }) {
  const { Icon, tone } = ICONS[monetization];
  const label = `Monetization: ${MONETIZATION_LABELS[monetization]}`;
  return (
    <span title={label} className="inline-flex shrink-0" data-monetization={monetization}>
      <Icon className={`size-5 ${tone}`} aria-hidden />
      <span className="sr-only">{label}</span>
    </span>
  );
}
