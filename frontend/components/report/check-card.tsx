import { SafeMarkdown } from "@/components/safe-markdown";
import { EvidenceItem } from "@/components/report/evidence-item";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import type { components } from "@/lib/api-types";
import { checkLabel, MONETIZATION_LABELS, VERDICT_LABELS } from "@/lib/labels";

type CheckResult = components["schemas"]["CheckResult"];

// One check of the report (the AI tool license or one platform). Sources are collapsed; the
// draft shows them open because the reviewer needs them.
export function CheckCard({ result, sourcesOpen }: { result: CheckResult; sourcesOpen: boolean }) {
  const overridden = result.overridden_by_human && result.original_verdict;
  return (
    <section className="neon-box flex flex-col gap-3 rounded-lg p-4" data-check={result.check}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="flex-1 font-medium">{checkLabel(result.check)}</h3>
        {overridden && <Badge variant="outline">Overridden by reviewer</Badge>}
        <VerdictBadge verdict={result.verdict} />
      </div>
      {overridden && result.original_verdict && (
        <p className="text-sm" data-testid="override-note">
          Model verdict: {VERDICT_LABELS[result.original_verdict]} → reviewer verdict:{" "}
          {VERDICT_LABELS[result.verdict]}
          {result.reviewer_note && <> — reason: {result.reviewer_note}</>}
        </p>
      )}
      {result.model_verdict && (
        <p className="text-xs text-muted-foreground" data-testid="verdict-adjusted">
          The model first answered “{VERDICT_LABELS[result.model_verdict]}”. The verdict was
          adjusted automatically because required actions are listed.
        </p>
      )}
      <div className="text-sm">
        <SafeMarkdown>{result.reasoning}</SafeMarkdown>
      </div>
      <p className="text-sm">
        <span className="text-muted-foreground">Monetization: </span>
        {MONETIZATION_LABELS[result.monetization]}
        <span className="text-muted-foreground">
          {" "}
          (you {result.intended_monetization ? "plan" : "do not plan"} to monetize)
        </span>
      </p>
      {result.monetization_note && (
        <div className="text-sm text-muted-foreground">
          <SafeMarkdown>{result.monetization_note}</SafeMarkdown>
        </div>
      )}
      {result.monetization_conditions && result.monetization_conditions.length > 0 && (
        <div data-testid="monetization-conditions">
          <p className="text-sm font-medium">Conditions for earning money</p>
          <ul className="list-disc pl-5 text-sm">
            {result.monetization_conditions.map((condition) => (
              <li key={condition}>
                <SafeMarkdown>{condition}</SafeMarkdown>
              </li>
            ))}
          </ul>
        </div>
      )}
      {result.original_monetization && (
        <p className="text-xs text-muted-foreground" data-testid="monetization-adjusted">
          The model first answered “{MONETIZATION_LABELS[result.original_monetization]}”. The result
          was adjusted automatically (see the note above).
        </p>
      )}
      {result.obligations && result.obligations.length > 0 && (
        <div>
          <p className="text-sm font-medium">Required actions</p>
          <ul className="list-disc pl-5 text-sm">
            {result.obligations.map((obligation) => (
              <li key={obligation}>
                <SafeMarkdown>{obligation}</SafeMarkdown>
              </li>
            ))}
          </ul>
        </div>
      )}
      {result.evidence && result.evidence.length > 0 ? (
        <details open={sourcesOpen} data-sources className="group">
          <summary className="cursor-pointer rounded text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring">
            Sources ({result.evidence.length})
          </summary>
          <ul className="mt-3 flex flex-col gap-3">
            {result.evidence.map((evidence) => (
              <EvidenceItem key={`${evidence.file}:${evidence.quote}`} evidence={evidence} />
            ))}
          </ul>
        </details>
      ) : (
        <p className="text-xs text-muted-foreground">No quote from a policy supports this result.</p>
      )}
    </section>
  );
}
