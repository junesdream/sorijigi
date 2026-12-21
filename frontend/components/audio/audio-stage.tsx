"use client";

import { useTranslations } from "next-intl";

import { CoverBody } from "@/components/audio/audio-cover";
import { DetectorBody } from "@/components/audio/audio-detector";
import { Hints, LandmarkList, NothingFound, StyleList } from "@/components/audio/audio-hint-lists";
import { RecognizedList } from "@/components/audio/audio-recognized";
import { AudioHintRow } from "@/components/audio/audio-hint-row";
import { StemsBody } from "@/components/audio/audio-stems";
import type { components } from "@/lib/api-types";

type S = components["schemas"];
export type StageResult =
  | S["AcoustidStage"]
  | S["RecognitionStage"]
  | S["LandmarkStage"]
  | S["StemsStage"]
  | S["CoverStage"]
  | S["DetectorStage"]
  | S["StyleStage"];
export type StageId = S["AudioJob"]["expected_stages"][number];

// The finished result of one stage: its hints, or the plain statement that nothing was found.
export function StageHints({ stage }: { stage: StageResult }) {
  const t = useTranslations("audio.check.recording");
  if (stage.stage === "A") {
    if (!stage.recordings?.length) return <NothingFound what="recording" />;
    return (
      <Hints>
        {stage.recordings.map((hit) => (
          <AudioHintRow
            key={hit.recording_id}
            title={hit.title ?? t("unnamed")}
            url={hit.url}
            detail={hit.artist ?? t("unknownArtist")}
            band={hit.band}
            score={hit.score.toFixed(2)}
            kind="fingerprint"
          />
        ))}
      </Hints>
    );
  }
  if (stage.stage === "A2") return <RecognizedList hits={stage.recordings ?? []} />;
  if (stage.stage === "B") return <LandmarkList hints={stage.hints ?? []} />;
  if (stage.stage === "F") return <DetectorBody stage={stage} />;
  if (stage.stage === "C") return <StemsBody stage={stage} />;
  if (stage.stage === "D") return <CoverBody stage={stage} />;
  return (
    <StyleList
      hits={stage.similarity?.hits ?? []}
      count={stage.similarity?.reference_count ?? 0}
    />
  );
}

// "Source": what the stage looked in, and with which version (names and ids, not translated).
export function stageSource(stage: StageResult): string {
  return [stage.reference_set, stage.model_revision].filter(Boolean).join(" · ");
}
