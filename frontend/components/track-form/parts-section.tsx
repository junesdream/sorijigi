"use client";

import { useTranslations } from "next-intl";
import { useFormContext } from "react-hook-form";

import { CheckboxGroup } from "@/components/track-form/checkbox-group";
import { useLabels } from "@/lib/use-labels";
import type { FormValues } from "@/lib/track-form-values";

export function PartsSection() {
  const t = useTranslations("trackForm.parts");
  const parts = useLabels().options.part;
  const { watch } = useFormContext<FormValues>();
  const noAiTool = watch("ai_tool") === "none";
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">{t("heading")}</h2>
      {noAiTool ? (
        <p className="text-base text-muted-foreground">{t("noAiTool")}</p>
      ) : (
        <CheckboxGroup name="ai_parts" legend={t("generated")} options={parts} />
      )}
      <CheckboxGroup name="human_parts" legend={t("human")} options={parts} />
    </section>
  );
}
