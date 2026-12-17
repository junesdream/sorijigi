import type { ReactNode } from "react";

import { AudioHintRow } from "@/components/audio/audio-hint-row";
import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type S = components["schemas"];
type Band = S["LandmarkHint"]["band"];

// What a band means, in words that do not claim more than a hint can.
export const MATCH_WORDS: Record<NonNullable<Band>, string> = {
  high: "Strong match – listen and compare before release.",
  medium: "Possible match – check by ear.",
  low: "Weak match – could be chance.",
};
const SOUND_WORDS: Record<NonNullable<Band>, string> = {
  high: "Very similar sound – listen and compare before release.",
  medium: "Some resemblance – a shared style cannot be told from a copy by the score alone.",
  low: "Little resemblance.",
};

const range = (from: number, to: number) => `${formatTrackLength(from)}–${formatTrackLength(to)}`;

export function Hints({ children }: { children: ReactNode }) {
  return <ol className="divide-y">{children}</ol>;
}

export function NothingFound({ what }: { what: string }) {
  return (
    <p className="text-base text-muted-foreground" data-testid="audio-nothing">
      {what} This does not show that the track is original.
    </p>
  );
}

// The landmark hints of stage B, for the full mix or for one stem.
export function LandmarkList({ hints }: { hints: S["LandmarkHint"][] }) {
  if (!hints.length) return <NothingFound what="No passage matched the references." />;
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
          scoreLabel="matching fingerprints"
          meaning={MATCH_WORDS[hit.band ?? "low"]}
        >
          <p className="text-sm" data-testid="audio-range">
            Your file {range(hit.query_start_s, hit.query_end_s)} matches{" "}
            {range(hit.reference_start_s, hit.reference_end_s)} in the reference.
          </p>
        </AudioHintRow>
      ))}
    </Hints>
  );
}

// The style hits of stage G, for the full mix or for one stem.
export function StyleList({ hits }: { hits: S["SimilarityHit"][] }) {
  if (!hits.length) return <NothingFound what="No reference sounds similar." />;
  return (
    <Hints>
      {hits.map((hit) => (
        <AudioHintRow
          key={`${hit.title}:${hit.artist}`}
          title={hit.title}
          url={hit.url}
          detail={`${hit.artist} · ${hit.license}`}
          band={hit.band}
          score={hit.score.toFixed(2)}
          scoreLabel="style similarity"
          meaning={SOUND_WORDS[hit.band]}
        />
      ))}
    </Hints>
  );
}
