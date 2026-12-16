"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { AlbumSelect } from "@/components/catalog/album-select";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ALBUM_PARTS, type AlbumTrack } from "@/lib/album-values";
import type { AlbumErrorCode } from "@/lib/album-csv";
import { TRACK_LIMITS } from "@/lib/api-limits";
import { useLabels } from "@/lib/use-labels";

const SAME = "same"; // the select value for "as for the album" (an empty value is no option)

// One track of the album: its title, what was made with AI (a tick means AI, no tick means
// human) and, if this track used another tool or plan, its own.
export function AlbumTrackRow({
  track, index, error, canRemove, onChange, onRemove,
}: {
  track: AlbumTrack;
  index: number;
  error?: AlbumErrorCode;
  canRemove: boolean;
  onChange: (patch: Partial<AlbumTrack>) => void;
  onRemove: () => void;
}) {
  const t = useTranslations("catalog.album.track");
  const tError = useTranslations("catalog.album.errors");
  const labels = useLabels();
  const sameOption = { value: SAME, label: t("same") };
  const number = index + 1;
  // Open from the start when the track already has its own tool or plan, so it is not hidden.
  const [open, setOpen] = useState(track.tool !== "" || track.plan !== "");
  return (
    <li
      className="flex flex-col gap-4 rounded-lg border border-border p-4"
      data-testid="album-track"
    >
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-base font-medium">{t("heading", { number })}</h3>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          disabled={!canRemove}
          onClick={onRemove}
          aria-label={t("removeLabel", { number })}
        >
          {t("remove")}
        </Button>
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor={`track-title-${track.id}`}>{t("title")}</Label>
        <Input
          id={`track-title-${track.id}`}
          maxLength={TRACK_LIMITS.titleMax}
          value={track.title}
          onChange={(e) => onChange({ title: e.target.value })}
          aria-invalid={!!error || undefined}
        />
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">{t("madeWithAi")}</legend>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {ALBUM_PARTS.map((part) => {
            const id = `track-${track.id}-${part.key}`;
            return (
              <div key={part.key} className="flex items-center gap-2">
                <Checkbox
                  id={id}
                  checked={track.ai[part.key]}
                  onCheckedChange={(checked) =>
                    onChange({ ai: { ...track.ai, [part.key]: checked === true } })
                  }
                />
                <Label htmlFor={id} className="font-normal">
                  {t(`parts.${part.key}`)}
                </Label>
              </div>
            );
          })}
        </div>
      </fieldset>
      <div className="flex items-center gap-2">
        <Checkbox
          id={`track-${track.id}-voice-clone`}
          checked={track.voice_clone}
          onCheckedChange={(checked) => onChange({ voice_clone: checked === true })}
        />
        <Label htmlFor={`track-${track.id}-voice-clone`} className="font-normal">
          {t("voiceClone")}
        </Label>
      </div>
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="cursor-pointer text-base underline underline-offset-4">
          {t("different")}
        </summary>
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <AlbumSelect
            id={`track-tool-${track.id}`}
            label={t("toolOf")}
            value={track.tool || SAME}
            onChange={(v) => onChange({ tool: v === SAME ? "" : (v as AlbumTrack["tool"]) })}
            options={[sameOption, ...labels.options.aiTool]}
          />
          <AlbumSelect
            id={`track-plan-${track.id}`}
            label={t("planOf")}
            value={track.plan || SAME}
            onChange={(v) => onChange({ plan: v === SAME ? "" : (v as AlbumTrack["plan"]) })}
            options={[sameOption, ...labels.options.plan]}
          />
          {track.tool === "other" && (
            <div className="flex flex-col gap-2 sm:col-span-2">
              <Label htmlFor={`track-tool-name-${track.id}`}>{t("toolName")}</Label>
              <Input
                id={`track-tool-name-${track.id}`}
                maxLength={TRACK_LIMITS.aiToolOtherNameMax}
                value={track.tool_other_name}
                onChange={(e) => onChange({ tool_other_name: e.target.value })}
              />
            </div>
          )}
        </div>
      </details>
      {error && (
        <p role="alert" className="text-base text-destructive" data-testid="track-error">
          {tError(error)}
        </p>
      )}
    </li>
  );
}
