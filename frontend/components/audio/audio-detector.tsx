import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type Detector = components["schemas"]["DetectorStage"];

const pct = (share: number) => `${(share * 100).toFixed(share < 0.1 ? 1 : 0)} %`;

// A detector that misses most of what it is meant to find must not be read as reassurance.
const WEAK_BELOW = 0.5;

// Stage F: the detector's answer in the same breath as what it got wrong in our test. Never
// "AI-generated: yes or no": it says what the detector does, and how often it is wrong.
export function DetectorBody({ stage }: { stage: Detector }) {
  const { rates, score, threshold, flagged } = stage;
  if (!rates || score == null || threshold == null) return null;
  const weak = rates.detection_rate < WEAK_BELOW;
  return (
    <div className="flex flex-col gap-3" data-testid="audio-detector">
      <p className="text-base font-medium" data-testid="audio-detector-answer">
        {flagged
          ? "The detector flags typical Suno or Udio artefacts in this track."
          : "The detector does not flag typical Suno or Udio artefacts in this track."}
      </p>
      <p className="text-base" data-testid="audio-detector-rates">
        In our test, the same detector flagged {rates.human_flagged} of {rates.human_tracks} human
        tracks ({pct(rates.false_positive_rate)}; at most {pct(rates.false_positive_upper95)} with
        95 % confidence) and {rates.ai_detected} of {rates.ai_tracks} Suno tracks of the same audio
        format ({pct(rates.detection_rate)}).
        {weak && flagged === false
          ? " So “not flagged” is no sign that the track was made by a person."
          : ""}
        {weak && flagged
          ? " It misses most Suno tracks, and a flag can be wrong too."
          : ""}
      </p>
      <p className="text-sm text-muted-foreground" data-testid="audio-detector-window">
        Score {score.toFixed(2)} (flagged from {threshold.toFixed(2)}). It looked at{" "}
        {formatTrackLength(stage.window_start_s ?? 0)}–{formatTrackLength(stage.window_end_s ?? 0)}
        {stage.track_seconds != null && ` of ${formatTrackLength(stage.track_seconds)}`} only.
      </p>
      <p className="text-sm text-muted-foreground">
        It does not detect AI parts that were edited, mixed in or made with other tools.{" "}
        {rates.evaluation}
      </p>
      {stage.owner_only && (
        <p className="text-sm text-muted-foreground" data-testid="audio-owner-only">
          Only you see this result. It does not change the verdicts and is not shared.
        </p>
      )}
    </div>
  );
}
