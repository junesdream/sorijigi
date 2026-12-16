"use client";

import { AlbumSelect } from "@/components/catalog/album-select";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { AlbumErrors } from "@/lib/album-csv";
import type { AlbumValues } from "@/lib/album-values";
import { TRACK_LIMITS } from "@/lib/api-limits";
import {
  AI_TOOL_LABELS, DISTRIBUTOR_LABELS, labelOptions, PLAN_LABELS, PLATFORM_LABELS, PLATFORM_ORDER,
} from "@/lib/labels";
import type { OfficialDownload } from "@/lib/track-form-values";

export const AI_TOOLS = labelOptions(AI_TOOL_LABELS);
export const PLANS = labelOptions(PLAN_LABELS);
const DISTRIBUTORS = labelOptions(DISTRIBUTOR_LABELS);
const PLATFORMS = labelOptions(PLATFORM_LABELS);
const DOWNLOAD_LABELS: Record<OfficialDownload, string> = {
  yes: "Yes, from the tool's own download",
  no: "No",
  unknown: "I don't know",
};
const DOWNLOADS = labelOptions(DOWNLOAD_LABELS);

function FieldMessage({ message }: { message?: string }) {
  return message ? (
    <p role="alert" className="text-base text-destructive">
      {message}
    </p>
  ) : null;
}

// What every track of the release shares: the artist, the AI tool and its plan, how the audio was
// downloaded, where the release goes and whether it should earn money.
export function AlbumFields({
  values, errors, onChange,
}: {
  values: AlbumValues;
  errors: AlbumErrors | null; // null until the person tried to send
  onChange: (patch: Partial<AlbumValues>) => void;
}) {
  const platforms = values.target_platforms;
  const togglePlatform = (platform: string, on: boolean) => {
    const next = on ? [...platforms, platform] : platforms.filter((p) => p !== platform);
    onChange({
      target_platforms: PLATFORM_ORDER.filter((p) => next.includes(p)),
    });
  };
  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-medium">Album</h2>
        <div className="flex flex-col gap-2">
          <Label htmlFor="album-artist">Artist</Label>
          <Input
            id="album-artist"
            maxLength={TRACK_LIMITS.artistMax}
            value={values.artist}
            onChange={(e) => onChange({ artist: e.target.value })}
            aria-invalid={!!errors?.artist || undefined}
          />
          <FieldMessage message={errors?.artist} />
        </div>
        <div className="flex items-center gap-2">
          <Checkbox
            id="album-persona"
            checked={values.artist_is_ai_persona}
            onCheckedChange={(checked) => onChange({ artist_is_ai_persona: checked === true })}
          />
          <Label htmlFor="album-persona" className="font-normal">
            The artist is an AI persona
          </Label>
        </div>
      </section>
      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-medium">AI tool and plan</h2>
        <AlbumSelect
          id="album-ai-tool"
          label="AI tool"
          value={values.ai_tool}
          onChange={(v) => onChange({ ai_tool: v as AlbumValues["ai_tool"] })}
          options={AI_TOOLS}
          placeholder="Choose a tool"
          invalid={!!errors?.ai_tool}
        />
        <FieldMessage message={errors?.ai_tool} />
        {values.ai_tool === "other" && (
          <div className="flex flex-col gap-2">
            <Label htmlFor="album-tool-name">Name of the tool</Label>
            <Input
              id="album-tool-name"
              maxLength={TRACK_LIMITS.aiToolOtherNameMax}
              value={values.ai_tool_other_name}
              onChange={(e) => onChange({ ai_tool_other_name: e.target.value })}
            />
          </div>
        )}
        <AlbumSelect
          id="album-plan"
          label="Plan when the tracks were generated"
          value={values.plan_at_generation}
          onChange={(v) => onChange({ plan_at_generation: v as AlbumValues["plan_at_generation"] })}
          options={PLANS}
        />
        <AlbumSelect
          id="album-download"
          label="Downloaded officially from the tool?"
          value={values.official_download}
          onChange={(v) => onChange({ official_download: v as OfficialDownload })}
          options={DOWNLOADS}
        />
      </section>
      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-medium">Target platforms</h2>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">Where will the album be released?</legend>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {PLATFORMS.map((option) => (
              <div key={option.value} className="flex items-center gap-2">
                <Checkbox
                  id={`album-platform-${option.value}`}
                  checked={platforms.includes(option.value as AlbumValues["target_platforms"][number])}
                  onCheckedChange={(checked) => togglePlatform(option.value, checked === true)}
                />
                <Label htmlFor={`album-platform-${option.value}`} className="font-normal">
                  {option.label}
                </Label>
              </div>
            ))}
          </div>
          <FieldMessage message={errors?.target_platforms} />
        </fieldset>
        {platforms.includes("youtube_music_cid") && (
          <AlbumSelect
            id="album-distributor"
            label="Distributor (for Content ID)"
            value={values.distributor}
            onChange={(v) => onChange({ distributor: v as AlbumValues["distributor"] })}
            options={DISTRIBUTORS}
          />
        )}
        <div className="flex items-center gap-2">
          <Checkbox
            id="album-monetize"
            checked={values.monetize}
            onCheckedChange={(checked) => onChange({ monetize: checked === true })}
          />
          <Label htmlFor="album-monetize" className="font-normal">
            I want to earn money with this album
          </Label>
        </div>
      </section>
    </div>
  );
}
