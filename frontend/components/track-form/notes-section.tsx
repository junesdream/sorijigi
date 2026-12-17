"use client";

import { useTranslations } from "next-intl";
import { useFormContext } from "react-hook-form";

import { FieldError } from "@/components/track-form/field-error";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { TRACK_LIMITS } from "@/lib/api-limits";
import type { FormValues } from "@/lib/track-form-values";

export function NotesSection() {
  const t = useTranslations("trackForm.notes");
  const { register, watch } = useFormContext<FormValues>();
  const remaining = TRACK_LIMITS.notesMax - watch("notes").length;
  return (
    <section className="flex flex-col gap-2">
      <Label htmlFor="notes">{t("label")}</Label>
      <Textarea id="notes" rows={4} maxLength={TRACK_LIMITS.notesMax} {...register("notes")} />
      <p className="text-right text-base text-muted-foreground">{t("remaining", { count: remaining })}</p>
      <FieldError name="notes" />
    </section>
  );
}
