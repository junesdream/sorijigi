"use client";

import { useTranslations } from "next-intl";

import { Hints, NothingFound } from "@/components/audio/audio-hint-lists";
import { AudioHintRow } from "@/components/audio/audio-hint-row";
import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

// Stage A2: the recordings a recognition service named, each with the excerpt it was named for.
// No score and no band: the service gives none, and its error rate was not measured here.
export function RecognizedList({ hits }: { hits: components["schemas"]["RecognizedHint"][] }) {
  const t = useTranslations("audio.check.recognized");
  if (!hits.length) return <NothingFound what="recognition" />;
  return (
    <Hints>
      {hits.map((hit) => (
        <AudioHintRow
          key={`${hit.title}|${hit.artist}`}
          title={hit.title}
          url={hit.url ?? ""}
          detail={[hit.artist, hit.album, hit.release_date?.slice(0, 4)].filter(Boolean).join(" · ")}
          band={null}
          score=""
          kind="recognized"
        >
          <p className="text-sm text-muted-foreground" data-testid="audio-recognized-excerpt">
            {t("excerpt", {
              start: formatTrackLength(hit.excerpt_start_s),
              end: formatTrackLength(hit.excerpt_end_s),
            })}
            {hit.timecode && <>, {t("at", { timecode: hit.timecode })}</>}
          </p>
        </AudioHintRow>
      ))}
    </Hints>
  );
}
