"use client";

import { useFormContext } from "react-hook-form";

import { FieldError } from "@/components/track-form/field-error";
import { SelectField } from "@/components/track-form/select-field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { TRACK_LIMITS } from "@/lib/api-limits";
import { AI_TOOL_LABELS, labelOptions, PLAN_LABELS } from "@/lib/labels";
import type { FormValues, OfficialDownload } from "@/lib/track-form-values";

const AI_TOOLS = labelOptions(AI_TOOL_LABELS);
const PLANS = labelOptions(PLAN_LABELS);
const DOWNLOAD_LABELS: Record<OfficialDownload, string> = {
  yes: "Yes, from the tool's own download",
  no: "No",
  unknown: "I don't know",
};
const DOWNLOADS = labelOptions(DOWNLOAD_LABELS);

export function AiToolSection() {
  const { register, watch } = useFormContext<FormValues>();
  const aiTool = watch("ai_tool");
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">AI tool and plan</h2>
      <SelectField name="ai_tool" label="AI tool" options={AI_TOOLS} placeholder="Choose a tool" />
      {aiTool === "other" && (
        <div className="flex flex-col gap-2">
          <Label htmlFor="ai_tool_other_name">Name of the tool</Label>
          <Input
            id="ai_tool_other_name"
            maxLength={TRACK_LIMITS.aiToolOtherNameMax}
            {...register("ai_tool_other_name")}
          />
          <FieldError name="ai_tool_other_name" />
        </div>
      )}
      <SelectField name="plan_at_generation" label="Plan when the track was generated" options={PLANS} />
      <SelectField name="official_download" label="Downloaded officially from the tool?" options={DOWNLOADS} />
    </section>
  );
}
