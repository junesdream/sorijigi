"use client";

import { Controller, useFormContext } from "react-hook-form";

import { FieldError } from "@/components/track-form/field-error";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import type { FormValues } from "@/lib/track-form-values";

type BooleanField = "is_remix" | "voice_clone_of_other_person" | "artist_is_ai_persona" | "monetize";

// One yes/no field of the API as a single checkbox.
export function CheckboxField({ name, label }: { name: BooleanField; label: string }) {
  const { control } = useFormContext<FormValues>();
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-2">
        <Controller
          control={control}
          name={name}
          render={({ field }) => (
            <Checkbox
              id={name}
              checked={field.value}
              onCheckedChange={(checked) => field.onChange(checked === true)}
            />
          )}
        />
        <Label htmlFor={name} className="font-normal">
          {label}
        </Label>
      </div>
      <FieldError name={name} />
    </div>
  );
}
