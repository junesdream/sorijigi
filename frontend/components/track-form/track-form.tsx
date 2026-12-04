"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { FormProvider, useForm } from "react-hook-form";

import { AiToolSection } from "@/components/track-form/ai-tool-section";
import { AudioSection } from "@/components/track-form/audio-section";
import { NotesSection } from "@/components/track-form/notes-section";
import { PartsSection } from "@/components/track-form/parts-section";
import { PersonaSection } from "@/components/track-form/persona-section";
import { PlatformsSection } from "@/components/track-form/platforms-section";
import { TrackInfoSection } from "@/components/track-form/track-info-section";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { rememberAudio } from "@/lib/audio-preview";
import { submitAudioInfo } from "@/lib/submit-audio";
import { submitTrack } from "@/lib/submit-track";
import { EMPTY_VALUES, EXAMPLE_VALUES, type FormValues } from "@/lib/track-form-values";
import { useAudioMode } from "@/lib/use-audio-mode";
import { Equalizer } from "@/components/equalizer";

export function TrackForm() {
  const router = useRouter();
  const form = useForm<FormValues>({ defaultValues: EMPTY_VALUES });
  const [alerts, setAlerts] = useState<string[]>([]);
  const [redirecting, setRedirecting] = useState(false);
  const audioMode = useAudioMode();
  const [audio, setAudio] = useState<File | null>(null);
  const { handleSubmit, reset, setError, clearErrors } = form;

  async function onSubmit(values: FormValues) {
    setAlerts([]);
    clearErrors();
    const result = await submitTrack(values);
    if (result.kind === "created") {
      setRedirecting(true); // stay disabled until the next page has taken over
      if (audio && audioMode === "light") {
        // The run exists either way. If reading the file fails, the run page shows why and
        // lets the person try again; the file is kept in memory for its player.
        const sent = await submitAudioInfo(result.runId, audio);
        rememberAudio(result.runId, audio, sent.kind === "error" ? sent.message : undefined);
      }
      router.push(`/runs/${result.runId}`);
    } else if (result.kind === "invalid") {
      for (const [name, message] of Object.entries(result.fieldErrors)) {
        setError(name as keyof FormValues, { type: "server", message });
      }
      setAlerts(result.otherErrors);
    } else {
      setAlerts([result.message]);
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
                  {alerts.map((message) => (
                    <p key={message}>{message}</p>
                  ))}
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
            {audioMode === "light" && (
              <AudioSection file={audio} onChange={setAudio} disabled={busy} />
            )}
            <div className="flex gap-3">
              <Button type="submit" disabled={busy}>
                {busy ? <><Equalizer size="xs" />Submitting…</> : "Check track"}
              </Button>
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => {
                  reset(EXAMPLE_VALUES);
                  setAlerts([]);
                }}
              >
                Load example
              </Button>
            </div>
          </form>
        </FormProvider>
      </CardContent>
    </Card>
  );
}
