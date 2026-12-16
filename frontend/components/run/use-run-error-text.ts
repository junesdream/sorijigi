"use client";

import { useTranslations } from "next-intl";

import { useProblemText } from "@/lib/api-problem";
import type { RunError } from "@/lib/run-error";

// The sentence for a RunError in the page's language.
export function useRunErrorText(): (error: RunError) => string {
  const t = useTranslations("run.error");
  const problemText = useProblemText();
  return (error) => {
    switch (error.kind) {
      case "not_found":
        return t("notFound");
      case "conflict":
        return t("conflict");
      case "network":
        return problemText({ code: "unreachable" });
      case "failed":
        return t("failed", { detail: error.detail });
      case "other":
        if (error.source === "stream" && error.status === 401) {
          return problemText({ code: "accessCodeRejected" });
        }
        return error.source === "load"
          ? t("loadFailed", { status: error.status })
          : t("streamFailed", { status: error.status });
    }
  };
}
