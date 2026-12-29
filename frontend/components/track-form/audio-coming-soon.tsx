"use client";

import { useTranslations } from "next-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

// Shown in place of the upload when the server runs without audio (AUDIO_MODE=off): what the
// audio check will do, with a button that cannot be used. No file input, so nothing is sent.
export function AudioComingSoon() {
  const t = useTranslations("trackForm.audio.comingSoon");
  return (
    <section
      aria-labelledby="audio-soon-title"
      className="flex flex-col gap-2"
      data-testid="audio-coming-soon"
    >
      <h2 id="audio-soon-title" className="flex flex-wrap items-center gap-2 text-base font-medium">
        {t("title")}
        <Badge variant="outline">{t("badge")}</Badge>
      </h2>
      <p id="audio-soon-note" className="text-base text-muted-foreground">
        {t("description")}
      </p>
      <Button
        type="button"
        variant="outline"
        className="self-start"
        disabled
        aria-describedby="audio-soon-note"
      >
        {t("action")}
      </Button>
    </section>
  );
}
