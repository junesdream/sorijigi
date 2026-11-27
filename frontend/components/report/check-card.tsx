import { EvidenceItem } from "@/components/report/evidence-item";
import { Badge } from "@/components/ui/badge";
import { VerdictBadge } from "@/components/verdict-badge";
import type { components } from "@/lib/api-types";
import { checkLabel, MONETIZATION_LABELS, VERDICT_LABELS } from "@/lib/labels";

type CheckResult = components["schemas"]["CheckResult"];

// One check of the report (the AI tool license or one platform). Plain text only.
export function CheckCard({ result }: { result: CheckResult }) {
  const overridden = result.overridden_by_human && result.original_verdict;
  return (
    <section className="flex flex-col gap-3 rounded-lg border p-4" data-check={result.check}>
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
      <p className="text-sm whitespace-pre-wrap">{result.reasoning}</p>
      <p className="text-sm">
        <span className="text-muted-foreground">Monetization: </span>
        {MONETIZATION_LABELS[result.monetization]}
        {result.monetization_note && ` — ${result.monetization_note}`}
        <span className="text-muted-foreground">
          {" "}
          (you {result.intended_monetization ? "plan" : "do not plan"} to monetize)
        </span>
      </p>
      {result.obligations && result.obligations.length > 0 && (
        <div>
          <p className="text-sm font-medium">Required actions</p>
          <ul className="list-disc pl-5 text-sm">
            {result.obligations.map((obligation) => (
              <li key={obligation}>{obligation}</li>
            ))}
          </ul>
        </div>
      )}
      {result.evidence && result.evidence.length > 0 ? (
        <ul className="flex flex-col gap-3">
          {result.evidence.map((evidence) => (
            <EvidenceItem key={`${evidence.file}:${evidence.quote}`} evidence={evidence} />
          ))}
        </ul>
      ) : (
        <p className="text-xs text-muted-foreground">No quote from a policy supports this result.</p>
      )}
    </section>
  );
}
