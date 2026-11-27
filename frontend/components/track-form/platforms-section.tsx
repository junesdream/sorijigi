"use client";

import { useFormContext } from "react-hook-form";

import { CheckboxField } from "@/components/track-form/checkbox-field";
import { CheckboxGroup } from "@/components/track-form/checkbox-group";
import { SelectField } from "@/components/track-form/select-field";
import { DISTRIBUTOR_LABELS, labelOptions, PLATFORM_LABELS } from "@/lib/labels";
import type { FormValues } from "@/lib/track-form-values";

const PLATFORMS = labelOptions(PLATFORM_LABELS);
const DISTRIBUTORS = labelOptions(DISTRIBUTOR_LABELS);

export function PlatformsSection() {
  const { watch } = useFormContext<FormValues>();
  // Only the YouTube Music / Content ID check uses the distributor.
  const usesDistributor = watch("target_platforms").includes("youtube_music_cid");
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">Target platforms</h2>
      <CheckboxGroup name="target_platforms" legend="Where will it be released?" options={PLATFORMS} />
      {usesDistributor && (
        <SelectField
          name="distributor"
          label="Distributor (for Content ID)"
          options={DISTRIBUTORS}
        />
      )}
      <CheckboxField name="monetize" label="I want to earn money with this track" />
    </section>
  );
}
