"use client";

import { BadgeDollarSign, Ban, CircleAlert, CircleHelp, Lock } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ComponentType } from "react";

import type { components } from "@/lib/api-types";
import { useLabels } from "@/lib/use-labels";

type Monetization = components["schemas"]["CheckResult"]["monetization"];

// One shape per answer, so the colour is not the only difference.
const ICONS: Record<Monetization, { Icon: ComponentType<{ className?: string }>; tone: string }> = {
  allowed: { Icon: BadgeDollarSign, tone: "text-neon-green" },
  conditional: { Icon: CircleAlert, tone: "text-neon-yellow" },
  not_allowed: { Icon: Ban, tone: "text-destructive" },
  unclear: { Icon: CircleHelp, tone: "text-muted-foreground" },
};

// `blockedByLicense`: the AI tool's license does not allow earning money, so a platform tile
// shows a lock instead of the platform's own answer (which cannot be used then).
export function MonetizationIcon({
  monetization, blockedByLicense = false,
}: {
  monetization: Monetization;
  blockedByLicense?: boolean;
}) {
  const t = useTranslations("report.monetizationIcon");
  const labels = useLabels();
  const { Icon, tone } = blockedByLicense
    ? { Icon: Lock, tone: "text-destructive" }
    : ICONS[monetization];
  const label = t("label", {
    value: blockedByLicense ? t("blockedByLicense") : labels.monetization(monetization),
  });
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
