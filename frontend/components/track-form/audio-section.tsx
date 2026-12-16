"use client";

import { useState, type ChangeEvent } from "react";

import { AudioPlayer } from "@/components/audio/audio-player";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatBytes } from "@/lib/format";
import type { AudioMeta } from "@/lib/track-draft";

export const AUDIO_MAX_BYTES = 20 * 1024 * 1024; // only to save a round trip: the server decides

// AUDIO_MODE=light: an optional audio file. It is played here from the browser (nothing is
// uploaded for that); the form sends it right after the run is created.
//
// `previous`: the file of a restored draft. The draft keeps no file (only its name and size), so
// the section says so and asks for the file again.
export function AudioSection({
  file, previous, onChange, disabled,
}: {
  file: File | null;
  previous: AudioMeta | null;
  onChange: (file: File | null) => void;
  disabled: boolean;
}) {
  const [error, setError] = useState<string | null>(null);

  function pick(event: ChangeEvent<HTMLInputElement>) {
    const picked = event.target.files?.[0] ?? null;
    const tooLarge = picked !== null && picked.size > AUDIO_MAX_BYTES;
    setError(tooLarge ? "The file is too large. The limit is 20 MB." : null);
    onChange(tooLarge ? null : picked);
    if (tooLarge) event.target.value = "";
  }

  return (
    <section className="flex flex-col gap-2" data-testid="audio-section">
      <Label htmlFor="track-audio">Audio file (optional)</Label>
      <Input
        id="track-audio"
        type="file"
        accept=".wav,.flac,.mp3"
        onChange={pick}
        disabled={disabled}
      />
      <p className="text-base text-muted-foreground">
        Optional. This does not change the result. We show the file&apos;s length, format and tags in
        the report and let you play it. The file is not saved. WAV, FLAC or MP3, up to 20 MB.
      </p>
      {error && (
        <p role="alert" className="text-base text-destructive">
          {error}
        </p>
      )}
      {!file && previous && (
        <p className="text-base text-muted-foreground" data-testid="audio-draft-note">
          Your saved draft had “{previous.name}” ({formatBytes(previous.size)}). A draft does not
          keep the file: pick it again to include it.
        </p>
      )}
      {file && <AudioPlayer file={file} />}
    </section>
  );
}
