import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api-types";
import { safeHttpUrl } from "@/lib/safe-url";

type AudioSimilarity = components["schemas"]["AudioSimilarity"];
type Band = components["schemas"]["SimilarityHit"]["band"];

// What the numbers behind the bands are (docs/evaluation/audio_eval.md).
const EVALUATION = "an evaluation with 130 altered copies and 47 unrelated tracks";

function summary(band: Band, referenceCount: number): string {
  switch (band) {
    case "high":
      return "Very similar sound – listen and compare before release.";
    case "medium":
      return "Some resemblance in sound – the score alone cannot tell a shared style from an altered copy.";
    case "low":
      return `No close match among the ${referenceCount} references – this does not prove originality.`;
  }
}

// The audio hint: the most similar licensed reference songs. Neutral on purpose (no warning
// colors, no verdict): it is a style similarity, not evidence of anything. Also printed.
export function AudioHintCard({ audio }: { audio: AudioSimilarity }) {
  return (
    <Card className="w-full" data-testid="audio-hint">
      <CardHeader>
        <CardTitle>Sounds similar to</CardTitle>
        <CardDescription>
          Style similarity, 0–1 (higher = more similar sound), compared with{" "}
          {audio.reference_count} licensed reference songs.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {audio.top_band && (
          <p className="text-base font-medium" data-testid="audio-summary">
            {summary(audio.top_band, audio.reference_count)}
          </p>
        )}
        <ol className="divide-y">
          {audio.hits.map((hit) => {
            const href = safeHttpUrl(hit.url);
            return (
              <li
                key={`${hit.title}:${hit.artist}`}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2"
              >
                <div className="min-w-0 flex-1 basis-48">
                  <p className="text-base font-medium break-words">
                    {href ? (
                      <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
                        {hit.title}
                      </a>
                    ) : (
                      hit.title
                    )}
                  </p>
                  <p className="text-sm text-muted-foreground break-words">
                    {hit.artist} · {hit.license}
                  </p>
                </div>
                <Badge
                  variant="outline"
                  className={hit.band === "high" ? "font-bold" : undefined}
                  aria-label={`${hit.band} style similarity ${hit.score.toFixed(2)}`}
                  data-testid="audio-band"
                >
                  {hit.band} · {hit.score.toFixed(2)}
                </Badge>
              </li>
            );
          })}
        </ol>
        <p className="text-base text-muted-foreground">{audio.note}</p>
        <p className="text-base text-muted-foreground">Bands come from {EVALUATION}.</p>
      </CardContent>
    </Card>
  );
}
