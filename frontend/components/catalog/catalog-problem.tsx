import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { CatalogRowIssue } from "@/lib/submit-catalog";

export type Problem = { message: string; issues: CatalogRowIssue[] };

function issueText({ row, field, message }: CatalogRowIssue): string {
  const where = row === 0 ? "File" : `Row ${row}`;
  return `${where}${field ? ` · ${field}` : ""}: ${message}`;
}

// What the server said about a catalog it did not create: one line per problem, so it is fixed
// once. Shared by the album form and the CSV upload (a row is a track of the album).
export function CatalogProblem({ problem }: { problem: Problem }) {
  return (
    <Alert variant="destructive" data-testid="catalog-problem">
      <AlertTitle>{problem.message}</AlertTitle>
      {problem.issues.length > 0 && (
        <AlertDescription>
          <ul className="list-disc pl-5">
            {problem.issues.map((issue, index) => (
              <li key={index}>{issueText(issue)}</li>
            ))}
          </ul>
        </AlertDescription>
      )}
    </Alert>
  );
}

// The problem to show for a result of submitCatalog that did not create a catalog.
export function problemOf(
  result: { kind: "rejected"; detail: string; errors: CatalogRowIssue[] } | { kind: "error"; message: string },
): Problem {
  return result.kind === "rejected"
    ? { message: result.detail, issues: result.errors }
    : { message: result.message, issues: [] };
}
