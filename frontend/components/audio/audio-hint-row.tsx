import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import type { components } from "@/lib/api-types";
import { safeHttpUrl } from "@/lib/safe-url";

type Band = components["schemas"]["LandmarkHint"]["band"];

// One hint of one stage: what it points to (a link to its source), who and under which license,
// a score band, and room for the stage's own details (offsets, ...).
export function AudioHintRow({
  title, url, detail, band, score, scoreLabel, meaning, children,
}: {
  title: string;
  url: string;
  detail: string;
  band: Band | undefined;
  score: string;
  scoreLabel: string; // what the score counts, for screen readers: "fingerprint matches"
  meaning: string; // one sentence for the band
  children?: ReactNode;
}) {
  const href = safeHttpUrl(url);
  return (
    <li className="flex flex-col gap-1 py-3" data-testid="audio-hint-row">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <div className="min-w-0 flex-1 basis-48">
          <p className="text-base font-medium break-words">
            {href ? (
              <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
                {title}
              </a>
            ) : (
              title
            )}
          </p>
          <p className="text-sm text-muted-foreground break-words">{detail}</p>
        </div>
        {band && (
          <Badge
            variant="outline"
            className={band === "high" ? "font-bold" : undefined}
            aria-label={`${band}, ${scoreLabel} ${score}`}
            data-testid="audio-band"
          >
            {band} · {score}
          </Badge>
        )}
      </div>
      {children}
      <p className="text-sm text-muted-foreground">{meaning}</p>
    </li>
  );
}
