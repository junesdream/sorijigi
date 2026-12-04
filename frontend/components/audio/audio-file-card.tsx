import { AudioPlayer } from "@/components/audio/audio-player";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { components } from "@/lib/api-types";
import { formatBytes, formatTrackLength } from "@/lib/format";

type AudioFileInfo = components["schemas"]["AudioFileInfo"];

// AUDIO_MODE=light: what was read from the uploaded file. No similarity and no verdict. The tags
// were written by whoever made the file: shown as plain text, never given to a model.
export function AudioFileCard({ info, file }: { info: AudioFileInfo; file?: File }) {
  const rows: [string, string | null][] = [
    ["Format", info.format],
    ["Length", formatTrackLength(info.duration_s)],
    ["Sample rate", `${info.sample_rate} Hz`],
    ["Channels", info.channels === 1 ? "mono" : info.channels === 2 ? "stereo" : `${info.channels}`],
    ["Bitrate", info.bitrate_kbps ? `${info.bitrate_kbps} kbps` : null],
    ["Size", formatBytes(info.size_bytes)],
    ["Tag: title", info.tags?.title ?? null],
    ["Tag: artist", info.tags?.artist ?? null],
    ["Tag: album", info.tags?.album ?? null],
  ];
  return (
    <Card className="w-full" data-testid="audio-file">
      <CardHeader>
        <CardTitle>Audio file</CardTitle>
        <CardDescription>Read from the uploaded file. The file itself is not stored.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {file && <AudioPlayer file={file} />}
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
        <p className="text-xs text-muted-foreground" data-testid="audio-file-note">
          {info.note}
        </p>
        {!file && (
          <p className="text-xs text-muted-foreground print:hidden">
            The player is only available in the browser tab where the file was picked.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
