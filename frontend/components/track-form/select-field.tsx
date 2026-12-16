"use client";

import { useTranslations } from "next-intl";
import { Controller, useFormContext } from "react-hook-form";

import { FieldError } from "@/components/track-form/field-error";
import { Label } from "@/components/ui/label";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import type { FormValues } from "@/lib/track-form-values";

type SelectName = "ai_tool" | "plan_at_generation" | "official_download" | "distributor";

export function SelectField({
  name, label, options, placeholder,
}: {
  name: SelectName;
  label: string;
  options: { value: string; label: string }[];
  placeholder?: string;
}) {
  const t = useTranslations("trackForm");
  const { control } = useFormContext<FormValues>();
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={name}>{label}</Label>
      <Controller
        control={control}
        name={name}
        render={({ field }) => (
          <Select value={field.value} onValueChange={field.onChange}>
            <SelectTrigger id={name} className="w-full">
              <SelectValue placeholder={placeholder ?? t("selectPlaceholder")} />
            </SelectTrigger>
            <SelectContent>
              {options.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
      />
      <FieldError name={name} />
    </div>
  );
}
