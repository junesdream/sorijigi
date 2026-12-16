"use client";

import { useTranslations } from "next-intl";

import { useProblemText } from "@/lib/api-problem";
import type { CatalogLoadError } from "@/lib/fetch-catalog";

// The text of a failed catalog load, in the language of the page.
export function useCatalogErrorText(): (error: CatalogLoadError) => string {
  const t = useTranslations("catalog.loadError");
  const problemText = useProblemText();
  return (error) => {
    if (error.code === "notFound") return t("notFound");
    if (error.code === "unexpected") return t("failed", { status: error.status });
    return problemText(error);
  };
}
