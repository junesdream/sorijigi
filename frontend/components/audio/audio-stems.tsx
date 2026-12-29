"use client";

import { useTranslations } from "next-intl";

import { LandmarkList, StyleList } from "@/components/audio/audio-hint-lists";
import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type S = components["schemas"];

// Stage C: the same two searches as for the whole file, run on the vocals and on the instrumental
// alone, so a passage that another track covers in the full mix can still show up.
export function StemsBody({ stage }: { stage: S["StemsStage"] }) {
  const t = useTranslations("audio.check.stems");
  const stems = stage.stems ?? [];
  return (
    <div className="flex flex-col gap-4" data-testid="audio-stems">
      {stems.map((stem) => (
        <section
          key={stem.stem}
          className="flex flex-col gap-2"
          data-testid={`audio-stem-${stem.stem}`}
        >
          <h4 className="text-base font-semibold">{t(stem.stem)}</h4>
          <p className="text-sm font-medium text-muted-foreground">{t("matching")}</p>
          <LandmarkList hints={stem.landmark ?? []} />
          {stem.style && (
            <>
              <p className="text-sm font-medium text-muted-foreground">{t("similar")}</p>
              <StyleList hits={stem.style.hits} count={stem.style.reference_count} />
            </>
          )}
        </section>
      ))}
      <p className="text-sm text-muted-foreground" data-testid="audio-stems-note">
        {stage.query_seconds != null &&
          `${t("firstSplit", { length: formatTrackLength(stage.query_seconds) })} `}
        {t("note")}
      </p>
    </div>
  );
}
