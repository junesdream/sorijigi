import { DetectorBody } from "@/components/audio/audio-detector";
import {
  Hints,
  LandmarkList,
  MATCH_WORDS,
  NothingFound,
  StyleList,
} from "@/components/audio/audio-hint-lists";
import { AudioHintRow } from "@/components/audio/audio-hint-row";
import { StemsBody } from "@/components/audio/audio-stems";
import type { components } from "@/lib/api-types";

type S = components["schemas"];
export type StageResult =
  | S["AcoustidStage"]
  | S["LandmarkStage"]
  | S["StemsStage"]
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
  C: {
    title: "Vocals and instrumental",
    about:
      "Splits the first two minutes into vocals and instrumental and searches each part, to find a reference hidden under another track.",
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
  if (stage.stage === "B") return <LandmarkList hints={stage.hints ?? []} />;
  if (stage.stage === "F") return <DetectorBody stage={stage} />;
  if (stage.stage === "C") return <StemsBody stage={stage} />;
  return <StyleList hits={stage.similarity?.hits ?? []} />;
}

// "Source": what the stage looked in, and with which version.
export function stageSource(stage: StageResult): string {
  return [stage.reference_set, stage.model_revision].filter(Boolean).join(" · ");
}
