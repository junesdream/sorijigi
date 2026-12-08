import { BadgeDollarSign, Ban, CircleAlert, CircleHelp, Lock } from "lucide-react";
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

export const BLOCKED_BY_LICENSE = "Blocked by license";

// `blockedByLicense`: the AI tool's license does not allow earning money, so a platform tile
// shows a lock instead of the platform's own answer (which cannot be used then).
export function MonetizationIcon({
  monetization, blockedByLicense = false,
}: {
  monetization: Monetization;
  blockedByLicense?: boolean;
}) {
  const { Icon, tone } = blockedByLicense
    ? { Icon: Lock, tone: "text-destructive" }
    : ICONS[monetization];
  const label = `Monetization: ${blockedByLicense ? BLOCKED_BY_LICENSE : MONETIZATION_LABELS[monetization]}`;
  return (
    <span
      title={label}
      className="inline-flex shrink-0"
      data-monetization={blockedByLicense ? "blocked_by_license" : monetization}
    >
      <Icon className={`size-5 ${tone}`} aria-hidden />
      <span className="sr-only">{label}</span>
    </span>
  );
}
