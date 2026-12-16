"use client";

import { useTranslations } from "next-intl";
import { useFormContext } from "react-hook-form";

import type { FormValues } from "@/lib/track-form-values";

// The message under a field: a server (422) message set with setError. The server writes it in
// English, so it is shown behind a sentence in the page's language.
export function FieldError({ name }: { name: keyof FormValues }) {
  const t = useTranslations("trackForm");
  const {
    formState: { errors },
  } = useFormContext<FormValues>();
  const message = errors[name]?.message;
  return message ? (
    <p role="alert" className="text-base text-destructive">
      {t("serverMessage", { message: String(message) })}
    </p>
  ) : null;
}
