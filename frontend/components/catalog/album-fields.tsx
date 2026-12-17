"use client";

import { useTranslations } from "next-intl";

import { AlbumSelect } from "@/components/catalog/album-select";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { AlbumErrorCode, AlbumErrors } from "@/lib/album-csv";
import type { AlbumValues } from "@/lib/album-values";
import { TRACK_LIMITS } from "@/lib/api-limits";
import { PLATFORM_ORDER } from "@/lib/labels";
import type { OfficialDownload } from "@/lib/track-form-values";
import { useLabels } from "@/lib/use-labels";

const DOWNLOAD_VALUES: OfficialDownload[] = ["yes", "no", "unknown"];

function FieldMessage({ code }: { code?: AlbumErrorCode }) {
  const t = useTranslations("catalog.album.errors");
  return code ? (
    <p role="alert" className="text-base text-destructive">
      {t(code)}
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
  const t = useTranslations("catalog.album.fields");
  const labels = useLabels();
  const downloads = DOWNLOAD_VALUES.map((value) => ({ value, label: t(`download.${value}`) }));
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
        <h2 className="text-lg font-medium">{t("albumHeading")}</h2>
        <div className="flex flex-col gap-2">
          <Label htmlFor="album-artist">{t("artist")}</Label>
          <Input
            id="album-artist"
            maxLength={TRACK_LIMITS.artistMax}
            value={values.artist}
            onChange={(e) => onChange({ artist: e.target.value })}
            aria-invalid={!!errors?.artist || undefined}
          />
          <FieldMessage code={errors?.artist} />
        </div>
        <div className="flex items-center gap-2">
          <Checkbox
            id="album-persona"
            checked={values.artist_is_ai_persona}
            onCheckedChange={(checked) => onChange({ artist_is_ai_persona: checked === true })}
          />
          <Label htmlFor="album-persona" className="font-normal">
            {t("persona")}
          </Label>
        </div>
      </section>
      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-medium">{t("aiToolHeading")}</h2>
        <AlbumSelect
          id="album-ai-tool"
          label={t("aiTool")}
          value={values.ai_tool}
          onChange={(v) => onChange({ ai_tool: v as AlbumValues["ai_tool"] })}
          options={labels.options.aiTool}
          placeholder={t("aiToolPlaceholder")}
          invalid={!!errors?.ai_tool}
        />
        <FieldMessage code={errors?.ai_tool} />
        {values.ai_tool === "other" && (
          <div className="flex flex-col gap-2">
            <Label htmlFor="album-tool-name">{t("toolName")}</Label>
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
          label={t("plan")}
          value={values.plan_at_generation}
          onChange={(v) => onChange({ plan_at_generation: v as AlbumValues["plan_at_generation"] })}
          options={labels.options.plan}
        />
        <AlbumSelect
          id="album-download"
          label={t("officialDownload")}
          value={values.official_download}
          onChange={(v) => onChange({ official_download: v as OfficialDownload })}
          options={downloads}
        />
      </section>
      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-medium">{t("platformsHeading")}</h2>
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium">{t("platformsLegend")}</legend>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {labels.options.platform.map((option) => (
              <div key={option.value} className="flex items-center gap-2">
                <Checkbox
                  id={`album-platform-${option.value}`}
                  checked={platforms.includes(option.value)}
                  onCheckedChange={(checked) => togglePlatform(option.value, checked === true)}
                />
                <Label htmlFor={`album-platform-${option.value}`} className="font-normal">
                  {option.label}
                </Label>
              </div>
            ))}
          </div>
          <FieldMessage code={errors?.target_platforms} />
        </fieldset>
        {platforms.includes("youtube_music_cid") && (
          <AlbumSelect
            id="album-distributor"
            label={t("distributor")}
            value={values.distributor}
            onChange={(v) => onChange({ distributor: v as AlbumValues["distributor"] })}
            options={labels.options.distributor}
          />
        )}
        <div className="flex items-center gap-2">
          <Checkbox
            id="album-monetize"
            checked={values.monetize}
            onCheckedChange={(checked) => onChange({ monetize: checked === true })}
          />
          <Label htmlFor="album-monetize" className="font-normal">
            {t("monetize")}
          </Label>
        </div>
      </section>
    </div>
  );
}
