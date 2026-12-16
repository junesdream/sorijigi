"use client";

import { useTranslations } from "next-intl";
import { useState, type ChangeEvent } from "react";

import { AudioPlayer } from "@/components/audio/audio-player";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { components } from "@/lib/api-types";
import { formatBytes, formatTrackLength } from "@/lib/format";

type AudioFileInfo = components["schemas"]["AudioFileInfo"];

// AUDIO_MODE=light: what was read from the uploaded file. No similarity and no verdict. The tags
// were written by whoever made the file: shown as plain text, never given to a model.
// What was read is stored with the run, so this card is there on every visit; the audio is not,
// so the player needs the file again (picked here, played from the browser, never uploaded).
export function AudioFileCard({ info, file }: { info: AudioFileInfo; file?: File }) {
  const t = useTranslations("audio.file");
  const [again, setAgain] = useState<File | null>(null);
  const playable = file ?? again;

  function pickAgain(event: ChangeEvent<HTMLInputElement>) {
    setAgain(event.target.files?.[0] ?? null);
  }

  const rows: [string, string | null][] = [
    [t("rows.format"), info.format],
    [t("rows.length"), formatTrackLength(info.duration_s)],
    [t("rows.sampleRate"), `${info.sample_rate} Hz`],
    [
      t("rows.channels"),
      info.channels === 1 ? t("mono") : info.channels === 2 ? t("stereo") : `${info.channels}`,
    ],
    [t("rows.bitrate"), info.bitrate_kbps ? `${info.bitrate_kbps} kbps` : null],
    [t("rows.size"), formatBytes(info.size_bytes)],
    [t("rows.tagTitle"), info.tags?.title ?? null],
    [t("rows.tagArtist"), info.tags?.artist ?? null],
    [t("rows.tagAlbum"), info.tags?.album ?? null],
  ];
  return (
    <Card className="w-full" data-testid="audio-file">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription>{t("description")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {playable && <AudioPlayer file={playable} />}
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
          {rows
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="break-words">{value}</dd>
              </div>
            ))}
        </dl>
        <p className="text-base text-muted-foreground" data-testid="audio-file-note">
          {info.note}
        </p>
        {!file && (
          <div className="flex flex-col gap-2 print:hidden" data-testid="audio-again">
            <Label htmlFor="audio-again" className="font-normal text-muted-foreground">
              {again ? t("playingPicked") : t("pickAgainHint")}
            </Label>
            <Input
              id="audio-again"
              type="file"
              accept=".wav,.flac,.mp3"
              onChange={pickAgain}
              aria-label={t("pickAgainLabel")}
            />
            {again && again.size !== info.size_bytes && (
              <p role="status" className="text-base text-destructive" data-testid="audio-again-differs">
                {t("differs", { size: formatBytes(info.size_bytes) })}
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
