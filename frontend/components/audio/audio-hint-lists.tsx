"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { AudioHintRow } from "@/components/audio/audio-hint-row";
import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type S = components["schemas"];

export function Hints({ children }: { children: ReactNode }) {
  return <ol className="divide-y">{children}</ol>;
}

// What a stage says when it found nothing: plainly, and never as a sign of originality.
export function NothingFound({
  what,
}: {
  what: "recording" | "recognition" | "passage" | "sound" | "cover";
}) {
  const t = useTranslations("audio.check.nothing");
  return (
    <p className="text-base text-muted-foreground" data-testid="audio-nothing">
      {t(what)}
    </p>
  );
}

// The landmark hints of stage B, for the full mix or for one stem.
export function LandmarkList({ hints }: { hints: S["LandmarkHint"][] }) {
  const t = useTranslations("audio.check");
  if (!hints.length) return <NothingFound what="passage" />;
  return (
    <Hints>
      {hints.map((hit) => (
        <AudioHintRow
          key={hit.reference.id}
          title={hit.reference.title}
          url={hit.reference.url}
          detail={`${hit.reference.artist} · ${hit.reference.license}`}
          band={hit.band}
          score={String(hit.score)}
          kind="passage"
        >
          <p className="text-sm" data-testid="audio-range">
            {t("range", {
              from: formatTrackLength(hit.query_start_s),
              to: formatTrackLength(hit.query_end_s),
              referenceFrom: formatTrackLength(hit.reference_start_s),
              referenceTo: formatTrackLength(hit.reference_end_s),
            })}
          </p>
        </AudioHintRow>
      ))}
    </Hints>
  );
}

// The style hits of stage G, for the full mix or for one stem. Without bands (the large reference
// set, where a shared style scores like a copy) they are the nearest references, said once.
export function StyleList({ hits, count }: { hits: S["SimilarityHit"][]; count: number }) {
  const t = useTranslations("audio.check.sound");
  if (!hits.length) return <NothingFound what="sound" />;
  const unbanded = hits.every((hit) => !hit.band);
  return (
    <>
    {unbanded && (
      <p className="text-sm text-muted-foreground" data-testid="audio-style-nearest">
        {t("nearest", { count })}
      </p>
    )}
    <Hints>
      {hits.map((hit) => (
        <AudioHintRow
          key={`${hit.title}:${hit.artist}`}
          title={hit.title}
          url={hit.url}
          detail={`${hit.artist} · ${hit.license}`}
          band={hit.band}
          score={hit.score.toFixed(2)}
          kind="style"
        />
      ))}
    </Hints>
    </>
  );
}
