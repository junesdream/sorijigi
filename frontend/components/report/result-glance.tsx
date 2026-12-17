"use client";

import { ChevronRight } from "lucide-react";
import { useTranslations } from "next-intl";

import { InlineMarkdown } from "@/components/inline-markdown";
import { MonetizationIcon } from "@/components/report/monetization-icon";
import type { components } from "@/lib/api-types";
import { Link } from "@/i18n/navigation";
import { VERDICT_VALUES } from "@/lib/labels";
import { useLabels } from "@/lib/use-labels";
import { VERDICT_TONES } from "@/lib/verdict-tones";

type CheckResult = components["schemas"]["CheckResult"];
type Verdict = components["schemas"]["Verdict"];

const VERDICTS = VERDICT_VALUES;

function CountTile({ verdict, count }: { verdict: Verdict; count: number }) {
  const labels = useLabels();
  return (
    <li
      className={`flex flex-col rounded-lg border p-3 ${VERDICT_TONES[verdict]}`}
      data-count={verdict}
    >
      <span className="text-2xl font-bold leading-none">{count}</span>
      <span className="mt-1 text-sm font-medium">{labels.verdict(verdict)}</span>
    </li>
  );
}

// The first required action as the model wrote it (obligations[0]); nothing is parsed.
function FirstAction({ result }: { result: CheckResult }) {
  const t = useTranslations("report.glance");
  const first = result.obligations?.[0];
  if (!first) {
    return <p className="truncate text-base text-muted-foreground">{t("noAction")}</p>;
  }
  return (
    <p className="truncate text-base" title={first} data-testid="first-action">
      <InlineMarkdown>{first}</InlineMarkdown>
    </p>
  );
}

function CheckTile({
  result, runId, blocked,
}: {
  result: CheckResult;
  runId: string;
  blocked: boolean;
}) {
  const t = useTranslations("report.glance");
  const labels = useLabels();
  const lock = blocked && result.check !== "license";
  const aria = t(lock ? "tileAriaBlocked" : "tileAria", {
    check: labels.check(result.check),
    verdict: labels.verdict(result.verdict),
  });
  return (
    <li className="min-w-0" data-glance={result.check}>
      <Link
        href={`/runs/${runId}/checks/${result.check}`}
        className={`flex h-full min-w-0 flex-col gap-1 rounded-lg border p-3 transition-shadow hover:shadow-[0_0_14px_currentColor] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${VERDICT_TONES[result.verdict]}`}
        aria-label={aria}
      >
        <div className="flex items-center gap-2">
          <span className="min-w-0 flex-1 truncate text-sm font-medium">
            {labels.check(result.check)}
          </span>
          <MonetizationIcon
            monetization={result.monetization}
            blockedByLicense={lock}
          />
          <ChevronRight className="size-4 shrink-0" aria-hidden />
        </div>
        <span className="text-sm font-semibold uppercase tracking-wide">
          {labels.verdict(result.verdict)}
        </span>
        <div className="text-foreground">
          <FirstAction result={result} />
        </div>
      </Link>
    </li>
  );
}

// "Result at a glance": how many checks ended in each verdict, then one tile per check (the AI
// tool license and each platform), each linking to its own page. Only existing report fields.
// `blocked`: the license does not allow earning money, so platform tiles show a lock.
export function ResultGlance({
  runId, checks, blocked = false,
}: {
  runId: string;
  checks: CheckResult[];
  blocked?: boolean;
}) {
  const t = useTranslations("report.glance");
  return (
    <section aria-labelledby="glance-title" className="flex flex-col gap-3" data-testid="glance">
      <h3 id="glance-title" className="font-medium">
        {t("title")}
      </h3>
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {VERDICTS.map((verdict) => (
          <CountTile
            key={verdict}
            verdict={verdict}
            count={checks.filter((result) => result.verdict === verdict).length}
          />
        ))}
      </ul>
      {checks.some((result) => result.verdict === "unclear") && (
        <p className="text-base text-muted-foreground" data-testid="unclear-what-now">
          {t("unclearWhatNow")}
        </p>
      )}
      <ul className="grid gap-2 sm:grid-cols-2">
        {checks.map((result) => (
          <CheckTile key={result.check} result={result} runId={runId} blocked={blocked} />
        ))}
      </ul>
    </section>
  );
}
