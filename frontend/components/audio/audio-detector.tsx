"use client";

import { useTranslations } from "next-intl";

import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type Detector = components["schemas"]["DetectorStage"];

const pct = (share: number) => `${(share * 100).toFixed(share < 0.1 ? 1 : 0)} %`;

// A detector that misses most of what it is meant to find must not be read as reassurance.
const WEAK_BELOW = 0.5;

// Stage F: the detector's answer in the same breath as what it got wrong in our test. Never
// "AI-generated: yes or no": it says what the detector does, and how often it is wrong.
export function DetectorBody({ stage }: { stage: Detector }) {
  const t = useTranslations("audio.check.detector");
  const { rates, score, threshold, flagged } = stage;
  if (!rates || score == null || threshold == null) return null;
  const weak = rates.detection_rate < WEAK_BELOW;
  const weakNote = weak ? t(flagged ? "weakFlagged" : "weakNotFlagged") : "";
  const window = {
    score: score.toFixed(2),
    threshold: threshold.toFixed(2),
    from: formatTrackLength(stage.window_start_s ?? 0),
    to: formatTrackLength(stage.window_end_s ?? 0),
  };
  return (
    <div className="flex flex-col gap-3" data-testid="audio-detector">
      <p className="text-base font-medium" data-testid="audio-detector-answer">
        {t(flagged ? "flagged" : "notFlagged")}
      </p>
      <p className="text-base" data-testid="audio-detector-rates">
        {t("rates", {
          humanFlagged: rates.human_flagged,
          humanTracks: rates.human_tracks,
          falsePositive: pct(rates.false_positive_rate),
          falsePositiveUpper: pct(rates.false_positive_upper95),
          aiDetected: rates.ai_detected,
          aiTracks: rates.ai_tracks,
          detectionRate: pct(rates.detection_rate),
        })}
        {weakNote && ` ${weakNote}`}
      </p>
      <p className="text-sm text-muted-foreground" data-testid="audio-detector-window">
        {stage.track_seconds != null
          ? t("windowOf", { ...window, total: formatTrackLength(stage.track_seconds) })
          : t("window", window)}
      </p>
      <p className="text-sm text-muted-foreground">
        {t("limits")} {t("evaluation")}
      </p>
      {stage.owner_only && (
        <p className="text-sm text-muted-foreground" data-testid="audio-owner-only">
          {t("ownerOnly")}
        </p>
      )}
    </div>
  );
}
