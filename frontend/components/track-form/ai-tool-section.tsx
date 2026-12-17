"use client";

import { useTranslations } from "next-intl";
import { useFormContext } from "react-hook-form";

import { FieldError } from "@/components/track-form/field-error";
import { SelectField } from "@/components/track-form/select-field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { TRACK_LIMITS } from "@/lib/api-limits";
import { useLabels } from "@/lib/use-labels";
import type { FormValues, OfficialDownload } from "@/lib/track-form-values";

export function AiToolSection() {
  const t = useTranslations("trackForm.aiTool");
  const labels = useLabels();
  const { register, watch } = useFormContext<FormValues>();
  const downloads = [
    { value: "yes", label: t("downloadYes") },
    { value: "no", label: t("downloadNo") },
    { value: "unknown", label: t("downloadUnknown") },
  ] satisfies { value: OfficialDownload; label: string }[];
  const aiTool = watch("ai_tool");
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">{t("heading")}</h2>
      <SelectField
        name="ai_tool"
        label={t("tool")}
        options={labels.options.aiTool}
        placeholder={t("toolPlaceholder")}
      />
      {aiTool === "other" && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="ai_tool_other_name">{t("otherName")}</Label>
          <Input
            id="ai_tool_other_name"
            maxLength={TRACK_LIMITS.aiToolOtherNameMax}
            {...register("ai_tool_other_name")}
          />
          <FieldError name="ai_tool_other_name" />
        </div>
      )}
      <SelectField name="plan_at_generation" label={t("plan")} options={labels.options.plan} />
      <SelectField name="official_download" label={t("download")} options={downloads} />
    </section>
  );
}
