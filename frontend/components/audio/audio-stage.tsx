import type { ReactNode } from "react";

import { DetectorBody } from "@/components/audio/audio-detector";
import { AudioHintRow } from "@/components/audio/audio-hint-row";
import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type S = components["schemas"];
type Band = S["LandmarkHint"]["band"];
export type StageResult =
  | S["AcoustidStage"]
  | S["LandmarkStage"]
  | S["DetectorStage"]
  | S["StyleStage"];
export type StageId = S["AudioJob"]["expected_stages"][number];

export const STAGE_TITLES: Record<StageId, { title: string; about: string }> = {
  A: {
    title: "Known recordings",
    about: "Looks the whole file up in the AcoustID database of released recordings.",
  },
  B: {
    title: "Matching passages",
    about: "Looks for passages that match the licensed reference tracks, and says where.",
  },
  F: {
    title: "AI-music detector",
    about: "A trained detector for typical Suno and Udio artefacts. Shown only to you.",
  },
  G: {
    title: "Similar sound",
    about: "Compares the overall sound (style) with the licensed reference tracks.",
  },
};

// What a band means, in words that do not claim more than a hint can.
const MATCH_WORDS: Record<NonNullable<Band>, string> = {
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

function Hints({ children }: { children: ReactNode }) {
  return <ol className="divide-y">{children}</ol>;
}

function NothingFound({ what }: { what: string }) {
  return (
    <p className="text-base text-muted-foreground" data-testid="audio-nothing">
      {what} This does not show that the track is original.
    </p>
  );
}

// The finished result of one stage: its hints, or the plain statement that nothing was found.
export function StageHints({ stage }: { stage: StageResult }) {
  if (stage.stage === "A") {
    if (!stage.recordings?.length) return <NothingFound what="No known recording matched." />;
    return (
      <Hints>
        {stage.recordings.map((hit) => (
          <AudioHintRow
            key={hit.recording_id}
            title={hit.title ?? "Unnamed recording"}
            url={hit.url}
            detail={hit.artist ?? "Unknown artist"}
            band={hit.band}
            score={hit.score.toFixed(2)}
            scoreLabel="fingerprint score"
            meaning={MATCH_WORDS[hit.band ?? "low"]}
          />
        ))}
      </Hints>
    );
  }
  if (stage.stage === "B") {
    if (!stage.hints?.length) return <NothingFound what="No passage matched the references." />;
    return (
      <Hints>
        {stage.hints.map((hit) => (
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
  if (stage.stage === "F") return <DetectorBody stage={stage} />;
  const hits = stage.similarity?.hits ?? [];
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

// "Source": what the stage looked in, and with which version.
export function stageSource(stage: StageResult): string {
  return [stage.reference_set, stage.model_revision].filter(Boolean).join(" · ");
}
