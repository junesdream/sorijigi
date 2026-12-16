"use client";

import { useTranslations } from "next-intl";
import { useFormContext } from "react-hook-form";

import { CheckboxField } from "@/components/track-form/checkbox-field";
import { CheckboxGroup } from "@/components/track-form/checkbox-group";
import { SelectField } from "@/components/track-form/select-field";
import { useLabels } from "@/lib/use-labels";
import type { FormValues } from "@/lib/track-form-values";

export function PlatformsSection() {
  const t = useTranslations("trackForm.platforms");
  const { options } = useLabels();
  const { watch } = useFormContext<FormValues>();
  // Only the YouTube Music / Content ID check uses the distributor.
  const usesDistributor = watch("target_platforms").includes("youtube_music_cid");
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">{t("heading")}</h2>
      <CheckboxGroup name="target_platforms" legend={t("where")} options={options.platform} />
      {usesDistributor && (
        <SelectField name="distributor" label={t("distributor")} options={options.distributor} />
      )}
      <CheckboxField name="monetize" label={t("monetize")} />
    </section>
  );
}
