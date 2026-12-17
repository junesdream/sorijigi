"use client";

import { useTranslations } from "next-intl";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useProblemText, type ApiProblem } from "@/lib/api-problem";
import type { CatalogRowIssue, SubmitCatalogResult } from "@/lib/submit-catalog";

// What went wrong, as data: the text is made in the language of the page when it is shown.
export type Problem =
  | { kind: "rejected"; detail: string; issues: CatalogRowIssue[] } // the server's own English text
  | { kind: "tooLarge" }
  | { kind: "problem"; problem: ApiProblem };

// What the server said about a catalog it did not create: one line per problem, so it is fixed
// once. Shared by the album form and the CSV upload (a row is a track of the album). The server's
// messages (`detail`, the row messages) are English; they come behind a translated sentence.
export function CatalogProblem({ problem }: { problem: Problem }) {
  const t = useTranslations("catalog.problem");
  const problemText = useProblemText();
  const issueText = ({ row, field, message }: CatalogRowIssue): string => {
    const where = row === 0 ? t("file") : t("row", { row });
    return `${where}${field ? ` · ${field}` : ""}: ${message}`;
  };
  const title =
    problem.kind === "rejected"
      ? t("rejected")
      : problem.kind === "tooLarge"
        ? t("tooLarge")
        : problemText(problem.problem);
  const issues = problem.kind === "rejected" ? problem.issues : [];
  const detail = problem.kind === "rejected" ? problem.detail : "";
  return (
    <Alert variant="destructive" data-testid="catalog-problem">
      <AlertTitle>{title}</AlertTitle>
      {(detail || issues.length > 0) && (
        <AlertDescription>
          {detail && <p>{t("serverMessage", { message: detail })}</p>}
          {issues.length > 0 && (
            <ul className="list-disc pl-5">
              {issues.map((issue, index) => (
                <li key={index}>{issueText(issue)}</li>
              ))}
            </ul>
          )}
        </AlertDescription>
      )}
    </Alert>
  );
}

// The problem to show for a result of submitCatalog that did not create a catalog.
export function problemOf(result: Exclude<SubmitCatalogResult, { kind: "created" }>): Problem {
  return result.kind === "rejected"
    ? { kind: "rejected", detail: result.detail, issues: result.errors }
    : { kind: "problem", problem: result.problem };
}
