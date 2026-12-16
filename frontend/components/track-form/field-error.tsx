"use client";

import { useFormContext } from "react-hook-form";

import type { FormValues } from "@/lib/track-form-values";

// The message under a field: a server (422) message set with setError.
export function FieldError({ name }: { name: keyof FormValues }) {
  const {
    formState: { errors },
  } = useFormContext<FormValues>();
  const message = errors[name]?.message;
  return message ? (
    <p role="alert" className="text-base text-destructive">
      {String(message)}
    </p>
  ) : null;
}
