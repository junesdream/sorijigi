import { CheckboxField } from "@/components/track-form/checkbox-field";

export function PersonaSection() {
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-lg font-medium">Voice and persona</h2>
      <CheckboxField
        name="voice_clone_of_other_person"
        label="A voice is cloned from another real person"
      />
      <CheckboxField name="artist_is_ai_persona" label="The artist is an AI persona" />
    </section>
  );
}
