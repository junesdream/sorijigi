"use client";

import { useEffect } from "react";

import { Button } from "@/components/ui/button";

// Opens every "Sources" section while printing (also for Ctrl/Cmd+P) and restores them after.
export function PrintControls() {
  useEffect(() => {
    let before: boolean[] = [];
    const sources = () => [...document.querySelectorAll<HTMLDetailsElement>("details[data-sources]")];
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
      Print / Save as PDF
    </Button>
  );
}
