import { LandmarkList, StyleList } from "@/components/audio/audio-hint-lists";
import type { components } from "@/lib/api-types";
import { formatTrackLength } from "@/lib/format";

type S = components["schemas"];

const STEM_TITLES: Record<S["StemHints"]["stem"], string> = {
  vocals: "Vocals",
  instrumental: "Instrumental",
};

// Stage C: the same two searches as for the whole file, run on the vocals and on the instrumental
// alone, so a passage that another track covers in the full mix can still show up.
export function StemsBody({ stage }: { stage: S["StemsStage"] }) {
  const stems = stage.stems ?? [];
  return (
    <div className="flex flex-col gap-4" data-testid="audio-stems">
      {stems.map((stem) => (
        <section
          key={stem.stem}
          className="flex flex-col gap-2"
          data-testid={`audio-stem-${stem.stem}`}
        >
          <h4 className="text-base font-semibold">{STEM_TITLES[stem.stem]}</h4>
          <p className="text-sm font-medium text-muted-foreground">Matching passages</p>
          <LandmarkList hints={stem.landmark ?? []} />
          {stem.style && (
            <>
              <p className="text-sm font-medium text-muted-foreground">Similar sound</p>
              <StyleList hits={stem.style.hits} />
            </>
          )}
        </section>
      ))}
      <p className="text-sm text-muted-foreground" data-testid="audio-stems-note">
        {stage.query_seconds != null &&
          `Only the first ${formatTrackLength(stage.query_seconds)} were split. `}
        The splitting is imperfect, and the strength shown is the one measured for whole files: a
        part has fewer fingerprints. Check by ear.
      </p>
    </div>
  );
}
