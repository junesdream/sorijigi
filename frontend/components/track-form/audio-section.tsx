"use client";

import { useTranslations } from "next-intl";
import { useState, type ChangeEvent } from "react";

import { AudioPlayer } from "@/components/audio/audio-player";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAudioProblemText, type AudioProblem } from "@/lib/audio-errors";
import { formatBytes } from "@/lib/format";
import type { AudioMeta } from "@/lib/track-draft";

export const AUDIO_MAX_BYTES = 20 * 1024 * 1024; // only to save a round trip: the server decides

// An optional audio file. It is played here from the browser (nothing is uploaded for that); the
// form sends it right after the run is created: in light mode to read its properties, in check
// mode to start the audio check (the run page's card then shows the job).
//
// `previous`: the file of a restored draft. The draft keeps no file (only its name and size), so
// the section says so and asks for the file again.
export function AudioSection({
  mode, excerptsSent = false, file, previous, onChange, disabled,
}: {
  mode: "light" | "check";
  excerptsSent?: boolean; // the check sends excerpts to a recognition service (stage A2)
  file: File | null;
  previous: AudioMeta | null;
  onChange: (file: File | null) => void;
  disabled: boolean;
}) {
  const t = useTranslations("trackForm.audio");
  const problemText = useAudioProblemText();
  const [error, setError] = useState<AudioProblem | null>(null);

  function pick(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0] ?? null;
    const tooLarge = picked !== null && picked.size > AUDIO_MAX_BYTES;
    setError(tooLarge ? { code: "tooLarge" } : null);
    onChange(tooLarge ? null : picked);
    if (tooLarge) event.target.value = "";
  }

  return (
    <section className="flex flex-col gap-2" data-testid="audio-section">
      <Label htmlFor="track-audio">{t("label")}</Label>
      <Input
        id="track-audio"
        type="file"
        accept=".wav,.flac,.mp3"
        onChange={pick}
        disabled={disabled}
      />
      <p className="text-base text-muted-foreground">
        {t(mode !== "check" ? "description"
          : excerptsSent ? "checkDescriptionExcerpts" : "checkDescription")}
      </p>
      {error && (
        <p role="alert" className="text-base text-destructive">
          {problemText(error)}
        </p>
      )}
      {!file && previous && (
        <p className="text-base text-muted-foreground" data-testid="audio-draft-note">
          {t("draftNote", { name: previous.name, size: formatBytes(previous.size) })}
        </p>
      )}
      {file && <AudioPlayer file={file} />}
    </section>
  );
}
