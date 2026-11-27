import { CheckboxField } from "@/components/track-form/checkbox-field";
import { CheckboxGroup } from "@/components/track-form/checkbox-group";
import { labelOptions, PLATFORM_LABELS } from "@/lib/labels";

const PLATFORMS = labelOptions(PLATFORM_LABELS);

export function PlatformsSection() {
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">Target platforms</h2>
      <CheckboxGroup name="target_platforms" legend="Where will it be released?" options={PLATFORMS} />
      <CheckboxField name="monetize" label="I want to earn money with this track" />
    </section>
  );
}
