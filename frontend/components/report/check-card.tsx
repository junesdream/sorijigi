import type { ReactNode } from "react";

import { SafeMarkdown } from "@/components/safe-markdown";
import { EvidenceItem } from "@/components/report/evidence-item";
import { LicenseReason } from "@/components/report/license-reason";
import { MonetizationIcon } from "@/components/report/monetization-icon";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import type { components } from "@/lib/api-types";
import { checkLabel, MONETIZATION_LABELS, VERDICT_LABELS } from "@/lib/labels";
import { blocksMonetization } from "@/lib/license-block";

type CheckResult = components["schemas"]["CheckResult"];

function Bullets({ title, items, testId }: { title: string; items: string[]; testId?: string }) {
  return (
    <div data-testid={testId}>
      <p className="text-base font-medium">{title}</p>
      <ul className="list-disc pl-5 text-base">
        {items.map((item) => (
          <li key={item}>
            <SafeMarkdown>{item}</SafeMarkdown>
          </li>
        ))}
      </ul>
    </div>
  );
}

// The full text of one check (the AI tool license or one platform): verdict, reasoning,
// monetization, to-dos and sources. The check page passes its checklist as `todos`, which then
// replaces the two bullet lists and comes first; the print copy of the report shows the bullets.
// Sources sit in a fold that printing opens (PrintControls, details[data-print-open]).
export function CheckCard({
  result, todos, sourcesOpen = false,
}: {
  result: CheckResult;
  todos?: ReactNode;
  sourcesOpen?: boolean;
}) {
  const overridden = result.overridden_by_human && result.original_verdict;
  const blocked = blocksMonetization(result); // the license page then has one reason box
  const conditions = result.monetization_conditions ?? [];
  const obligations = result.obligations ?? [];
  const bullets = (
    <>
      {conditions.length > 0 && (
        <Bullets title="Conditions for earning money" items={conditions} testId="monetization-conditions" />
      )}
      {obligations.length > 0 && <Bullets title="Required actions" items={obligations} />}
    </>
  );
  return (
    <section className="neon-box flex flex-col gap-3 rounded-lg p-4" data-check={result.check}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="flex-1 font-medium">{checkLabel(result.check)}</h3>
        {overridden && <Badge variant="outline">Overridden by reviewer</Badge>}
        <VerdictBadge verdict={result.verdict} />
      </div>
      {overridden && result.original_verdict && (
        <p className="text-base" data-testid="override-note">
          Model verdict: {VERDICT_LABELS[result.original_verdict]} → reviewer verdict:{" "}
          {VERDICT_LABELS[result.verdict]}
          {result.reviewer_note && <> — reason: {result.reviewer_note}</>}
        </p>
      )}
      {!blocked && result.model_verdict && (
        <p className="text-base text-muted-foreground" data-testid="verdict-adjusted">
          The model first answered “{VERDICT_LABELS[result.model_verdict]}”. The verdict was
          adjusted automatically because required actions are listed.
        </p>
      )}
      {blocked ? (
        <LicenseReason result={result} />
      ) : (
        <p className="flex items-start gap-2 text-base">
          <MonetizationIcon monetization={result.monetization} />
          <span>
            <span className="text-muted-foreground">Monetization: </span>
            {MONETIZATION_LABELS[result.monetization]}
            <span className="text-muted-foreground">
              {" "}
              (you {result.intended_monetization ? "plan" : "do not plan"} to monetize)
            </span>
          </span>
        </p>
      )}
      {todos}
      <div className="text-base">
        <SafeMarkdown>{result.reasoning}</SafeMarkdown>
      </div>
      {!blocked && result.monetization_note && (
        <div className="text-base text-muted-foreground">
          <SafeMarkdown>{result.monetization_note}</SafeMarkdown>
        </div>
      )}
      {!blocked && result.original_monetization && (
        <p className="text-base text-muted-foreground" data-testid="monetization-adjusted">
          The model first answered “{MONETIZATION_LABELS[result.original_monetization]}”. The result
          was adjusted automatically (see the note above).
        </p>
      )}
      {!todos && bullets}
      {result.evidence && result.evidence.length > 0 ? (
        <details open={sourcesOpen} data-print-open data-sources>
          <summary className="cursor-pointer rounded text-base font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
            Sources ({result.evidence.length})
          </summary>
          <ul className="mt-3 flex flex-col gap-3">
            {result.evidence.map((evidence) => (
              <EvidenceItem key={`${evidence.file}:${evidence.quote}`} evidence={evidence} />
            ))}
          </ul>
        </details>
      ) : (
        <p className="text-base text-muted-foreground">No quote from a policy supports this result.</p>
      )}
    </section>
  );
}
