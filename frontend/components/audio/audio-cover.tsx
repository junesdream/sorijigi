"use client";

import { useTranslations } from "next-intl";

import { Hints, NothingFound } from "@/components/audio/audio-hint-lists";
import { AudioHintRow } from "@/components/audio/audio-hint-row";
import type { components } from "@/lib/api-types";

// Stage D: the references whose chords (and, where it ran, melody) the track follows. The score
// is how far above the other references it is, in standard deviations: one decimal.
export function CoverBody({ stage }: { stage: components["schemas"]["CoverStage"] }) {
  const t = useTranslations("audio.check.cover");
  const hints = stage.hints ?? [];
  if (!hints.length) return <NothingFound what="cover" />;
  return (
    <>
      <Hints>
        {hints.map((hit) => (
          <AudioHintRow
            key={hit.reference.id}
            title={hit.reference.title}
            url={hit.reference.url}
            detail={`${hit.reference.artist} · ${hit.reference.license}`}
            band={hit.band}
            score={hit.score.toFixed(1)}
            kind="cover"
          >
            {hit.melody != null && (
              <p className="text-sm" data-testid="audio-cover-melody">
                {t("melody", { score: hit.melody.toFixed(1) })}
              </p>
            )}
          </AudioHintRow>
        ))}
      </Hints>
      <p className="text-sm text-muted-foreground" data-testid="audio-cover-limits">
        {t("limits")}
      </p>
    </>
  );
}
