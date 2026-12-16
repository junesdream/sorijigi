"use client";

import { TriangleAlert } from "lucide-react";
import { useTranslations } from "next-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

// Shown after "Load example": the form holds made-up data, and sending it would check a track
// that is not the person's own. Yellow like the other "be careful" status colours.
export function ExampleNotice({ onClear, disabled }: { onClear: () => void; disabled: boolean }) {
  const t = useTranslations("trackForm");
  return (
    <Alert
      className="border-neon-yellow/60 bg-neon-yellow/15 text-neon-yellow"
      data-testid="example-notice"
    >
      <TriangleAlert aria-hidden />
      <AlertTitle className="font-semibold">{t("example.title")}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-2 text-foreground">
        <p>{t("example.body")}</p>
        <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={onClear}>
          {t("actions.clear")}
        </Button>
      </AlertDescription>
    </Alert>
  );
}
