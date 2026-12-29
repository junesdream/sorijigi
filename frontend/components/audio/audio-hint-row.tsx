"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api-types";
import { safeHttpUrl } from "@/lib/safe-url";

type Band = components["schemas"]["LandmarkHint"]["band"];

// What the score counts: a fingerprint score (stage A), matching fingerprints (stage B), a style
// similarity (stage G) or how far the chords are above chance (stage D). It picks the
// screen-reader text and the sentence for the band. A name from a recognition service (stage A2)
// has neither score nor band: its sentence says that.
export type ScoreKind = "fingerprint" | "passage" | "style" | "cover" | "recognized";

const MEANING = { fingerprint: "match", passage: "match", style: "sound", cover: "cover" } as const;

// One hint of one stage: what it points to (a link to its source), who and under which license,
// a score band, and room for the stage's own details (offsets, ...).
export function AudioHintRow({
  title, url, detail, band, score, kind, children,
}: {
  title: string;
  url: string;
  detail: string;
  band: Band | undefined;
  score: string;
  kind: ScoreKind;
  children?: ReactNode;
}) {
  const t = useTranslations("audio");
  const href = safeHttpUrl(url);
  const bandText = band ? t(`hint.band.${band}`) : "";
  // What a band means, in words that do not claim more than a hint can. A style hit without a
  // band (a reference set whose scores do not separate copies) says it once, under its list.
  const meaning =
    kind === "recognized" ? t("check.recognized.meaning")
      : band || kind !== "style" ? t(`check.${MEANING[kind]}.${band ?? "low"}`) : "";
  return (
    <li className="flex flex-col gap-1 py-3" data-testid="audio-hint-row">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <div className="min-w-0 flex-1 basis-48">
          <p className="text-base font-medium break-words">
            {href ? (
              <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
                {title}
              </a>
            ) : (
              title
            )}
          </p>
          <p className="text-sm text-muted-foreground break-words">{detail}</p>
        </div>
        {band && (
          <Badge
            variant="outline"
            className={band === "high" ? "font-bold" : undefined}
            aria-label={kind === "recognized" ? bandText
              : t(`check.scoreLabel.${kind}`, { band: bandText, score })}
            data-testid="audio-band"
          >
            {bandText} · {score}
          </Badge>
        )}
      </div>
      {children}
      {meaning && <p className="text-sm text-muted-foreground">{meaning}</p>}
    </li>
  );
}
