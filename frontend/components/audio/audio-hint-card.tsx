"use client";

import { useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api-types";
import { safeHttpUrl } from "@/lib/safe-url";

type AudioSimilarity = components["schemas"]["AudioSimilarity"];


// The audio hint: the most similar licensed reference songs. Neutral on purpose (no warning
// colors, no verdict): it is a style similarity, not evidence of anything. Also printed.
export function AudioHintCard({ audio }: { audio: AudioSimilarity }) {
  const t = useTranslations("audio.hint");
  return (
    <Card className="w-full" data-testid="audio-hint">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description", { count: audio.reference_count })}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {audio.top_band && (
          <p className="text-base font-medium" data-testid="audio-summary">
            {t(`summary.${audio.top_band}`, { count: audio.reference_count })}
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
                {hit.band && ( // full mode's 28 references always have bands
                  <Badge
                    variant="outline"
                    className={hit.band === "high" ? "font-bold" : undefined}
                    aria-label={t("bandLabel", { band: t(`band.${hit.band}`), score: hit.score.toFixed(2) })}
                    data-testid="audio-band"
                  >
                    {t(`band.${hit.band}`)} · {hit.score.toFixed(2)}
                  </Badge>
                )}
              </li>
            );
          })}
        </ol>
        <p className="text-base text-muted-foreground">{audio.note}</p>
        <p className="text-base text-muted-foreground">{t("evaluation")}</p>
      </CardContent>
    </Card>
  );
}
