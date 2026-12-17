"use client";

import { useTranslations } from "next-intl";

import { SafeMarkdown } from "@/components/safe-markdown";
import type { components } from "@/lib/api-types";
import { safeHttpUrl } from "@/lib/safe-url";

type Evidence = components["schemas"]["Evidence"];

// The quote is snapshot text: safe markdown only. The source link only for http(s).
export function EvidenceItem({ evidence }: { evidence: Evidence }) {
  const t = useTranslations("report.evidence");
  const href = safeHttpUrl(evidence.url);
  const source = evidence.source ? `${evidence.source} · ${evidence.file}` : evidence.file;
  return (
    <li className="flex flex-col gap-1">
      <blockquote className="border-l-2 pl-3 text-base">
        <SafeMarkdown>{evidence.quote}</SafeMarkdown>
      </blockquote>
      <p className="text-sm text-muted-foreground">
        {href ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
            {source}
          </a>
        ) : (
          source
        )}
        {evidence.as_of && ` · ${t("snapshot", { date: evidence.as_of })}`}
      </p>
    </li>
  );
}
