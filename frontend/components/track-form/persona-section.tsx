"use client";

import { useTranslations } from "next-intl";

import { CheckboxField } from "@/components/track-form/checkbox-field";

export function PersonaSection() {
  const t = useTranslations("trackForm.persona");
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">{t("heading")}</h2>
      <CheckboxField name="voice_clone_of_other_person" label={t("voiceClone")} />
      <CheckboxField name="artist_is_ai_persona" label={t("aiPersona")} />
    </section>
  );
}
