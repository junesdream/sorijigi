"use client";

import { useTranslations } from "next-intl";

import { StageHints, stageSource, type StageId, type StageResult } from "@/components/audio/audio-stage";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Equalizer } from "@/components/equalizer";
import { summarize, type AudioSummary } from "@/lib/audio-summary";
import { isActive, useAudioJob, type AudioJob } from "@/lib/use-audio-job";

type Waiting = "waiting" | "running" | "not run";

function state(job: AudioJob, id: StageId, done: StageResult[]): StageResult | Waiting {
  const result = done.find((s) => s.stage === id);
  if (result) return result;
  if (!isActive(job)) return "not run";
  const next = job.expected_stages.find((s) => !done.some((d) => d.stage === s));
  return job.status === "running" && next === id ? "running" : "waiting";
}

function StageBody({ result }: { result: StageResult | Waiting }) {
  const t = useTranslations("audio.check");
  if (result === "waiting" || result === "running") {
    return (
      <p className="flex items-center gap-2 text-base text-muted-foreground" data-testid="audio-stage-state">
        {result === "running" && <Equalizer size="xs" />}
        {t(`state.${result}`)}
      </p>
    );
  }
  if (result === "not run") {
    return (
      <p className="text-base text-muted-foreground" data-testid="audio-stage-state">
        {t("state.notRun")}
      </p>
    );
  }
  if (result.status !== "done") {
    return (
      <p className="text-base text-muted-foreground" data-testid="audio-stage-state">
        {t(result.status === "failed" ? "stageFailed" : "unavailable", { reason: result.reason })}
      </p>
    );
  }
  return (
    <>
      <StageHints stage={result} />
      <p className="text-sm text-muted-foreground" data-testid="audio-source">
        {t("source", { source: stageSource(result) })}
      </p>
    </>
  );
}

// The one line on top: the strongest find of all stages, or how far the job is.
function SummaryLine({ summary }: { summary: AudioSummary }) {
  const t = useTranslations("audio.check");
  if (summary.kind === "failed") return null; // the alert below says it
  let text: string;
  if (summary.kind === "active") {
    text = t("summary.active", { done: summary.done, total: summary.total });
  } else if (summary.kind === "match") {
    const { hit } = summary;
    text = t(`summary.${hit.band === "high" ? "high" : "medium"}`, {
      title: hit.title || t("recording.unnamed"),
      artist: hit.artist || t("recording.unknownArtist"),
      check: t(`stages.${hit.stage}.title`),
    });
  } else if (summary.kind === "recognized") {
    text = t("summary.recognized", { title: summary.title, artist: summary.artist });
  } else if (summary.kind === "weak") {
    text = t("summary.weak", { count: summary.count, checks: summary.checks });
  } else {
    text = t("summary.nothing", { checks: summary.checks });
  }
  const flagged = summary.kind !== "active" && summary.flagged;
  return (
    <p
      role="status"
      className="text-lg font-medium"
      data-testid="audio-summary"
      data-kind={summary.kind}
      data-band={summary.kind === "match" ? summary.hit.band : undefined}
    >
      {text}
      {flagged && <> {t("summary.flagged")}</>}
    </p>
  );
}

// The audio check (AUDIO_MODE=check): one line with the strongest find on top, and below it,
// folded away, one section per stage, each hint with its source, the time ranges and a score
// band. Neutral on purpose: hints to listen to, never a verdict; the note at the end says once
// what a hint is and is not. The card polls while the job runs. Also printed (unfolded).
export function AudioCheckCard({
  initial, onFinished,
}: {
  initial: AudioJob;
  onFinished?: () => void; // the job ended while the card watched it
}) {
  const t = useTranslations("audio.check");
  const { job, stalled } = useAudioJob(initial, onFinished);
  const done = job.stages ?? [];
  return (
    <Card className="w-full" data-testid="audio-check" data-status={job.status}>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-3">
          {t("title")}
          {isActive(job) && (
            <Badge variant="outline" data-testid="audio-job-status">
              <Equalizer size="xs" />
              {t(job.status === "queued" ? "status.queued" : "status.running")}
            </Badge>
          )}
        </CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <SummaryLine summary={summarize(job)} />
        {job.status === "failed" && (
          <Alert variant="destructive" data-testid="audio-job-error">
            <AlertDescription>{t("failed")}</AlertDescription>
          </Alert>
        )}
        {stalled && (
          <Alert data-testid="audio-job-stalled">
            <AlertDescription>{t("stalled")}</AlertDescription>
          </Alert>
        )}
        <details className="group" data-testid="audio-details">
          <summary className="cursor-pointer rounded text-base font-medium underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring print:hidden">
            {t("details")}
          </summary>
          <div className="mt-4 flex flex-col gap-6">
            {job.expected_stages.map((id) => (
              <section key={id} className="flex flex-col gap-2" data-testid={`audio-stage-${id}`}>
                <h3 className="text-lg font-semibold">{t(`stages.${id}.title`)}</h3>
                <p className="text-sm text-muted-foreground">{t(`stages.${id}.about`)}</p>
                <StageBody result={state(job, id, done)} />
              </section>
            ))}
          </div>
        </details>
        <p className="text-base text-muted-foreground" data-testid="audio-note">{t("note")}</p>
      </CardContent>
    </Card>
  );
}
