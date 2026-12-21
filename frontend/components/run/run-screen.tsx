"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { AudioCheckCard } from "@/components/audio/audio-check-card";
import { AudioFileCard } from "@/components/audio/audio-file-card";
import { AudioHintCard } from "@/components/audio/audio-hint-card";
import { AudioUploadCard } from "@/components/audio/audio-upload-card";
import { InputSummary } from "@/components/run/input-summary";
import { ReportView } from "@/components/report/report-view";
import { ReviewForm } from "@/components/review/review-form";
import { RecheckBanner } from "@/components/run/recheck-banner";
import { RunLoadError } from "@/components/run/run-error";
import { RunBanner } from "@/components/run/run-banner";
import { RunControls } from "@/components/run/run-controls";
import { StepTimeline } from "@/components/run/step-timeline";
import { UploadPackSection } from "@/components/upload-pack/upload-pack-section";
import { Badge } from "@/components/ui/badge";
import { APP_FULL_NAME } from "@/lib/brand";
import { Link } from "@/i18n/navigation";
import { NARROW } from "@/lib/layout";
import { totalCost } from "@/lib/run-steps";
import { recallAudio } from "@/lib/audio-preview";
import { useAudioMode } from "@/lib/use-audio-mode";
import { useLabels } from "@/lib/use-labels";
import { useRun } from "@/lib/use-run";
import { Equalizer, Loading } from "@/components/equalizer";

// Progress left (5 parts), report right (7 parts); `items-start` keeps the left cards their height.
const WIDE_GRID = "lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:items-start";

export function RunScreen({ runId }: { runId: string }) {
  const { view, steps, streaming, reconnecting, error, stop, resume, reload, retry } = useRun(runId);
  const audioMode = useAudioMode(); // only the upload card depends on it
  const t = useTranslations("run.header");
  const reportTitle = useTranslations("shell.pageTitle")("report");
  const labels = useLabels();

  const title = view?.input.title;
  useEffect(() => {
    if (title) document.title = `${reportTitle} · ${title} · ${APP_FULL_NAME}`;
  }, [title, reportTitle]);

  if (!view) {
    return error ? (
      <RunLoadError error={error} onRetry={retry} />
    ) : (
      <Loading />
    );
  }

  const hasReport = !!view.report;
  const status = streaming ? "running" : view.status;
  // Resume after a stop, a failed run, or a stream that broke before the run could continue.
  const badge = labels.runStatus(status, view.report?.status);
  // The upload pack exists only after a human approved the report (the API refuses otherwise).
  const canPack = view.status === "done" && !streaming && !!view.report && view.report.status !== "rejected";
  // Full mode adds the similarity result, light mode the file's properties, once each.
  // Check mode runs a job: one per run, but a failed one can be followed by another.
  const audioDone =
    audioMode === "full"
      ? view.audio
      : audioMode === "check"
        ? view.audio_check && view.audio_check.status !== "failed"
        : view.audio_file;
  const canAddAudio = !["done", "error"].includes(view.status) && !audioDone;
  const canResume = !streaming && ["interrupted", "error", "running", "created"].includes(view.status);

  return (
    <div className="flex w-full flex-col items-center gap-6 print:block">
      <div className="flex w-full flex-wrap items-center justify-between gap-x-4 gap-y-2 print:hidden">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-mono text-sm break-all text-muted-foreground">{t("runLabel", { id: runId })}</span>
          <Badge variant={badge.variant} data-testid="run-status">
            {status === "running" && <Equalizer size="xs" />}
            {badge.label}
          </Badge>
        </div>
        <Link href="/" className="rounded text-sm underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
          {t("newCheck")}
        </Link>
      </div>
      {view.needs_recheck && <RecheckBanner reasons={view.recheck_reasons ?? []} />}
      {/* From 1024 px the progress sits left and the report right; below that (and on a phone)
          everything is one column in the same order. Without a report the progress stays a
          readable column on its own. */}
      <div className={`grid w-full gap-6 print:block ${hasReport ? WIDE_GRID : ""}`}>
        <div
          className={`flex w-full flex-col items-center gap-6 print:hidden ${hasReport ? "" : NARROW}`}
        >
          <InputSummary input={view.input} />
          <StepTimeline input={view.input} steps={steps} runStatus={status} />
          <RunControls
            streaming={streaming}
            canResume={canResume}
            cost={totalCost(steps)}
            onStop={stop}
            onResume={resume}
          />
          <RunBanner
            status={status}
            streaming={streaming}
            reconnecting={reconnecting}
            error={error}
            reportStatus={view.report?.status}
            onReload={reload}
          />
        </div>
        {view.report && (
          <ReportView
            runId={runId}
            report={view.report}
            usage={view.usage ?? []}
            withAudio={!!(view.audio_check || view.audio || view.audio_file)}
          />
        )}
      </div>
      {canPack && (
        <div className={`${NARROW} print:hidden`}>
          <UploadPackSection runId={runId} title={view.input.title} onRefused={reload} />
        </div>
      )}
      {view.audio && (
        <div className={NARROW}>
          <AudioHintCard audio={view.audio} />
        </div>
      )}
      {view.audio_check && (
        <div className={NARROW}>
          <AudioCheckCard
            key={view.audio_check.job_id}
            initial={view.audio_check}
            onFinished={reload}
          />
        </div>
      )}
      {view.audio_file && (
        <div className={NARROW}>
          <AudioFileCard info={view.audio_file} file={recallAudio(runId)?.file} />
        </div>
      )}
      {canAddAudio && audioMode !== "off" && (
        <div className={`${NARROW} print:hidden`}>
          <AudioUploadCard runId={runId} mode={audioMode} onAnalysed={reload} />
        </div>
      )}
      {status === "review_required" && view.report && (
        <div className={`${NARROW} print:hidden`}>
          <ReviewForm
            runId={runId}
            report={view.report}
            reviewError={view.review_error}
            onSubmitted={reload}
          />
        </div>
      )}
    </div>
  );
}
