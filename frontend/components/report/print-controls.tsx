"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";

// Opens every "details" and "Sources" fold while printing (also Ctrl/Cmd+P), restores them after.
export function PrintControls() {
  const t = useTranslations("report.print");
  useEffect(() => {
    let before: boolean[] = [];
    const sources = () => [...document.querySelectorAll<HTMLDetailsElement>("details[data-print-open]")];
    const expand = () => {
      before = sources().map((details) => details.open);
      sources().forEach((details) => (details.open = true));
    };
    const restore = () => sources().forEach((details, i) => (details.open = before[i] ?? details.open));
    window.addEventListener("beforeprint", expand);
    window.addEventListener("afterprint", restore);
    return () => {
      window.removeEventListener("beforeprint", expand);
      window.removeEventListener("afterprint", restore);
    };
  }, []);

  return (
    <Button variant="outline" size="sm" onClick={() => window.print()} className="print:hidden">
      {t("button")}
    </Button>
  );
}
