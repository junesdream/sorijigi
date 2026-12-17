"use client";

import { useTranslations } from "next-intl";
import { useFormContext } from "react-hook-form";

import { CheckboxField } from "@/components/track-form/checkbox-field";
import { FieldError } from "@/components/track-form/field-error";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { TRACK_LIMITS } from "@/lib/api-limits";
import type { FormValues } from "@/lib/track-form-values";

function TextField({
  name, label, maxLength,
}: {
  name: "title" | "artist";
  label: string;
  maxLength: number;
}) {
  const { register } = useFormContext<FormValues>();
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={name}>{label}</Label>
      <Input id={name} maxLength={maxLength} {...register(name)} />
      <FieldError name={name} />
    </div>
  );
}

export function TrackInfoSection() {
  const t = useTranslations("trackForm.info");
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">{t("heading")}</h2>
      <TextField name="title" label={t("title")} maxLength={TRACK_LIMITS.titleMax} />
      <TextField name="artist" label={t("artist")} maxLength={TRACK_LIMITS.artistMax} />
      <CheckboxField name="is_remix" label={t("remix")} />
    </section>
  );
}
