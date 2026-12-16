"use client";

import { useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";

import { WordDiff } from "@/components/policies/word-diff";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { PolicyProblem, SnapshotCheckData } from "@/lib/fetch-policy-check";
import { formatTimestamp } from "@/lib/format";
import { safeHttpUrl } from "@/lib/safe-url";
import { useLabels } from "@/lib/use-labels";
import { usePolicyProblemText } from "@/lib/use-policy-check";
import { Equalizer } from "@/components/equalizer";

type Decision = "accept" | "dismiss";
type OnReview = (file: string, decision: Decision, note: string) => Promise<PolicyProblem | null>;

const bold = (chunks: ReactNode) => <strong>{chunks}</strong>;

function ReviewForm({ snapshot, onReview }: { snapshot: SnapshotCheckData; onReview: OnReview }) {
  const t = useTranslations("policies.review");
  const problemText = usePolicyProblemText();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<Decision | null>(null);
  const [error, setError] = useState<PolicyProblem | null>(null);
  const noteId = `note-${snapshot.file}`;

  async function decide(decision: Decision) {
    setBusy(decision);
    setError(null);
    const failure = await onReview(snapshot.file, decision, note);
    // On success the card re-renders with the stored decision, so only a failure is kept.
    if (failure) {
      setError(failure);
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-3 border-t pt-4">
      <p className="text-base text-muted-foreground">{t.rich("help", { b: bold })}</p>
      <div className="flex flex-col gap-2">
        <Label htmlFor={noteId}>{t("note")}</Label>
        <Textarea
          id={noteId}
          value={note}
          maxLength={500}
          rows={2}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{problemText(error)}</AlertDescription>
        </Alert>
      )}
      <div className="flex flex-wrap gap-3">
        <Button disabled={busy !== null} onClick={() => void decide("accept")}>
          {busy === "accept" ? <><Equalizer size="xs" />{t("saving")}</> : t("accept")}
        </Button>
        <Button variant="outline" disabled={busy !== null} onClick={() => void decide("dismiss")}>
          {busy === "dismiss" ? <><Equalizer size="xs" />{t("saving")}</> : t("dismiss")}
        </Button>
      </div>
    </div>
  );
}

function Decided({ review }: { review: NonNullable<SnapshotCheckData["review"]> }) {
  const t = useTranslations("policies.decided");
  const accepted = review.decision === "accept";
  const marked = review.runs_marked ?? [];
  return (
    <Alert data-testid="decided">
      <AlertDescription>
        <p className="font-medium">
          {t("decision", {
            decision: t(accepted ? "accepted" : "dismissed"),
            when: formatTimestamp(review.decided_at),
          })}
        </p>
        {review.note && <p>{t("note", { note: review.note })}</p>}
        {accepted && (
          <p>
            {marked.length === 0
              ? t("noRunMarked")
              : t("runsMarked", { count: marked.length })}
          </p>
        )}
      </AlertDescription>
    </Alert>
  );
}

const MAX_SHOWN = 3;

// A change the model judged relevant: its summary, the word diffs and the human decision.
export function ChangeCard({ snapshot, onReview }: { snapshot: SnapshotCheckData; onReview: OnReview }) {
  const t = useTranslations("policies.card");
  const labels = useLabels();
  const assessment = snapshot.assessment;
  const url = snapshot.url ? safeHttpUrl(snapshot.url) : null;
  const changes = snapshot.changes ?? [];
  const omitted = snapshot.changes_omitted ?? 0;
  if (!assessment) return null;
  return (
    <Card className="w-full" data-testid="change-card" data-file={snapshot.file}>
      <CardHeader className="flex-row flex-wrap items-center gap-3">
        <CardTitle className="flex-1">{snapshot.title ?? snapshot.file}</CardTitle>
        {assessment.topics?.map((topic) => (
          <Badge key={topic} variant="secondary">{labels.topic(topic)}</Badge>
        ))}
        <Badge variant="outline">
          {t("confidence", { level: t(`level.${assessment.confidence}`) })}
        </Badge>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-1 text-base">
          <p className="font-medium">{t("whatTheModelSees")}</p>
          <p data-testid="change-summary">{assessment.summary}</p>
          <p className="text-muted-foreground">{t("whyItMatters", { reasoning: assessment.reasoning })}</p>
          <p className="text-base text-muted-foreground">
            {t("disclaimer")}
            {url && (
              <>
                {" "}
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-4"
                >
                  {t("openLivePage")}
                </a>
              </>
            )}
          </p>
        </div>
        <ul className="flex flex-col gap-3">
          {changes.slice(0, MAX_SHOWN).map((change, i) => (
            <li key={i} className="neon-box flex flex-col gap-1 rounded-md p-3">
              <span className="text-sm text-muted-foreground">
                {t("passage", { section: change.section, kind: t(`kind.${change.kind}`) })}
              </span>
              <WordDiff diff={change.diff} />
            </li>
          ))}
        </ul>
        {(changes.length > MAX_SHOWN || omitted > 0) && (
          <details className="text-base">
            <summary className="cursor-pointer">
              {changes.length > MAX_SHOWN
                ? t("moreCount", { count: changes.length - MAX_SHOWN })
                : t("morePassages")}
              {omitted > 0 ? ` ${t("notStored", { omitted })}` : ""}
            </summary>
            <ul className="mt-3 flex flex-col gap-3">
              {changes.slice(MAX_SHOWN).map((change, i) => (
                <li key={i} className="neon-box flex flex-col gap-1 rounded-md p-3">
                  <span className="text-sm text-muted-foreground">{change.section}</span>
                  <WordDiff diff={change.diff} />
                </li>
              ))}
            </ul>
          </details>
        )}
        {snapshot.review ? <Decided review={snapshot.review} /> : <ReviewForm snapshot={snapshot} onReview={onReview} />}
      </CardContent>
    </Card>
  );
}
