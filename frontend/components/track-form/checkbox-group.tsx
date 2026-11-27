"use client";

import { Controller, useFormContext } from "react-hook-form";

import { FieldError } from "@/components/track-form/field-error";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import type { FormValues } from "@/lib/track-form-values";

type ListField = "ai_parts" | "human_parts" | "target_platforms";
type Option = { value: string; label: string };

// A list field of the API (array of enum values) as a group of checkboxes.
export function CheckboxGroup({
  name, legend, options,
}: {
  name: ListField;
  legend: string;
  options: Option[];
}) {
  const { control } = useFormContext<FormValues>();
  return (
    <Controller
      control={control}
      name={name}
      render={({ field }) => {
        const selected = field.value as string[];
        return (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">{legend}</legend>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {options.map((option) => {
                const id = `${name}-${option.value}`;
                return (
                  <div key={option.value} className="flex items-center gap-2">
                    <Checkbox
                      id={id}
                      checked={selected.includes(option.value)}
                      onCheckedChange={(checked) =>
                        field.onChange(
                          checked
                            ? [...selected, option.value]
                            : selected.filter((v) => v !== option.value),
                        )
                      }
                    />
                    <Label htmlFor={id} className="font-normal">
                      {option.label}
                    </Label>
                  </div>
                );
              })}
            </div>
            <FieldError name={name} />
          </fieldset>
        );
      }}
    />
  );
}
