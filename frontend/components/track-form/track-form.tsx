"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { FormProvider, useForm } from "react-hook-form";

import { AiToolSection } from "@/components/track-form/ai-tool-section";
import { AudioComingSoon } from "@/components/track-form/audio-coming-soon";
import { AudioSection } from "@/components/track-form/audio-section";
import { ExampleNotice } from "@/components/track-form/example-notice";
import { NotesSection } from "@/components/track-form/notes-section";
import { PartsSection } from "@/components/track-form/parts-section";
import { PersonaSection } from "@/components/track-form/persona-section";
import { PlatformsSection } from "@/components/track-form/platforms-section";
import { TrackInfoSection } from "@/components/track-form/track-info-section";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { useProblemText, type ApiProblem } from "@/lib/api-problem";
import { rememberAudio } from "@/lib/audio-preview";
import { submitAudioCheck, submitAudioInfo } from "@/lib/submit-audio";
import { submitTrack } from "@/lib/submit-track";
import {
  clearTrackDraft, loadTrackDraft, saveTrackDraft, type AudioMeta,
} from "@/lib/track-draft";
import {
  EMPTY_VALUES, exampleValues, isExampleValues, type FormValues,
} from "@/lib/track-form-values";
import { useAudioServer } from "@/lib/use-audio-mode";
import { Equalizer } from "@/components/equalizer";
import { useRouter } from "@/i18n/navigation";

// The form is a draft until it is sent: every change is kept in sessionStorage, so leaving the
// page (or a reload) does not lose it, and it is cleared once the run exists. The audio file
// cannot be kept, only its name and size, so the form asks for the file again.
export function TrackForm() {
  const router = useRouter();
  const t = useTranslations("trackForm");
  const language = useLocale();
  const problemText = useProblemText();
  // The gate renders this only in the browser, so reading the draft here cannot mismatch the
  // server HTML.
  const [draft] = useState(loadTrackDraft);
  const form = useForm<FormValues>({ defaultValues: draft?.values ?? EMPTY_VALUES });
  // What the server said about the form as a whole (English), or a failed call (a problem).
  const [alerts, setAlerts] = useState<(string | ApiProblem)[]>([]);
  // "Load example" puts made-up data in the form: say so until it is cleared or sent. A draft
  // that is still exactly the example (after a reload or coming back) keeps the notice.
  const [example, setExample] = useState(() => !!draft && isExampleValues(draft.values));
  const [redirecting, setRedirecting] = useState(false);
  const { mode: audioMode, excerptsSent, known: audioKnown } = useAudioServer();
  const [audio, setAudio] = useState<File | null>(null);
  const [audioMeta, setAudioMeta] = useState<AudioMeta | null>(draft?.audio ?? null);
  const { handleSubmit, reset, setError, clearErrors, subscribe, getValues } = form;

  useEffect(() => {
    // subscribe (not watch) keeps the draft up to date without re-rendering the form
    return subscribe({
      formState: { values: true },
      callback: ({ values }) => saveTrackDraft(values, audioMeta),
    });
  }, [subscribe, audioMeta]);
  useEffect(() => saveTrackDraft(getValues(), audioMeta), [getValues, audioMeta]);

  // Next keeps this page mounted (hidden) while the run page is shown and runs the cleanup of
  // its effects when it is hidden. "redirecting" must end then, so that coming back shows a
  // usable form. (Comparing usePathname() during render was racy: a hidden page may not render
  // the new path before the person is back.)
  useEffect(() => () => setRedirecting(false), []);

  function pickAudio(file: File | null) {
    setAudio(file);
    setAudioMeta(file ? { name: file.name, size: file.size } : null);
  }

  function clearForm() {
    reset(EMPTY_VALUES);
    pickAudio(null);
    setAlerts([]);
    setExample(false);
    clearTrackDraft();
  }

  async function onSubmit(values: FormValues) {
    setAlerts([]);
    clearErrors();
    const result = await submitTrack(values, language);
    if (result.kind === "created") {
      clearTrackDraft(); // the run exists: sending the same form again would make a second one
      setRedirecting(true); // stay disabled until the next page has taken over
      if (audio && audioMode === "light") {
        // The run exists either way. If reading the file fails, the run page shows why and
        // lets the person try again; the file is kept in memory for its player.
        const sent = await submitAudioInfo(result.runId, audio);
        rememberAudio(result.runId, audio, sent.kind === "error" ? sent.problem : undefined);
      } else if (audio && audioMode === "check") {
        // Starts the audio check job; the run page shows it next to the run. If it is refused
        // (busy, too long, unreachable), the run page's audio card keeps the file and says why.
        const sent = await submitAudioCheck(result.runId, audio);
        if (sent.kind === "error") rememberAudio(result.runId, audio, sent.problem);
      }
      reset(EMPTY_VALUES);
      pickAudio(null);
      setExample(false);
      clearTrackDraft();
      router.push(`/runs/${result.runId}`);
    } else if (result.kind === "invalid") {
      for (const [name, message] of Object.entries(result.fieldErrors)) {
        setError(name as keyof FormValues, { type: "server", message });
      }
      setAlerts(result.otherErrors);
    } else {
      setAlerts([result.problem]);
    }
  }

  const busy = form.formState.isSubmitting || redirecting;

  return (
    <Card className="w-full">
      <CardContent>
        <FormProvider {...form}>
          <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6" noValidate>
            {alerts.length > 0 && (
              <Alert variant="destructive">
                <AlertDescription>
                  {alerts.map((alert) => {
                    const message =
                      typeof alert === "string"
                        ? t("serverMessage", { message: alert })
                        : problemText(alert);
                    return <p key={message}>{message}</p>;
                  })}
                </AlertDescription>
              </Alert>
            )}
            <TrackInfoSection />
            <Separator />
            <AiToolSection />
            <Separator />
            <PartsSection />
            <Separator />
            <PersonaSection />
            <Separator />
            <PlatformsSection />
            <Separator />
            <NotesSection />
            {(audioMode === "light" || audioMode === "check") && (
              <AudioSection
                mode={audioMode}
                excerptsSent={excerptsSent}
                file={audio}
                previous={audioMeta}
                onChange={pickAudio}
                disabled={busy}
              />
            )}
            {audioKnown && audioMode === "off" && <AudioComingSoon />}
            {example && <ExampleNotice onClear={clearForm} disabled={busy} />}
            <div className="flex gap-3">
              <Button type="submit" disabled={busy}>
                {busy ? <><Equalizer size="xs" />{t("actions.submitting")}</> : t("actions.check")}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => {
                  reset(exampleValues(t("example.notes")));
                  setExample(true);
                  setAlerts([]);
                }}
              >
                {t("actions.loadExample")}
              </Button>
              {/* while the example notice is shown, its button is the one "Clear form" */}
              {!example && (
                <Button type="button" variant="ghost" disabled={busy} onClick={clearForm}>
                  {t("actions.clear")}
                </Button>
              )}
            </div>
          </form>
        </FormProvider>
      </CardContent>
    </Card>
  );
}
