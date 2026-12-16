"use client";

import { useState } from "react";

import { WordDiff } from "@/components/policies/word-diff";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { SnapshotCheckData } from "@/lib/fetch-policy-check";
import { formatTimestamp } from "@/lib/format";
import { TOPIC_LABELS } from "@/lib/labels";
import { safeHttpUrl } from "@/lib/safe-url";
import { Equalizer } from "@/components/equalizer";

type Decision = "accept" | "dismiss";

function ReviewForm({
  snapshot, onReview,
}: {
  snapshot: SnapshotCheckData;
  onReview: (file: string, decision: Decision, note: string) => Promise<string | null>;
}) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<Decision | null>(null);
  const [error, setError] = useState<string | null>(null);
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
      <p className="text-base text-muted-foreground">
        Open the live page and read the passage first. <strong>Accept</strong> = the change is real:
        finished runs whose approved report cites this policy are marked &quot;needs recheck&quot;.{" "}
        <strong>Dismiss</strong> = it does not matter. A decision is final; nothing else is changed.
      </p>
      <div className="flex flex-col gap-2">
        <Label htmlFor={noteId}>Note (optional)</Label>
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
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      <div className="flex flex-wrap gap-3">
        <Button disabled={busy !== null} onClick={() => void decide("accept")}>
          {busy === "accept" ? <><Equalizer size="xs" />Saving…</> : "Accept change"}
        </Button>
        <Button variant="outline" disabled={busy !== null} onClick={() => void decide("dismiss")}>
          {busy === "dismiss" ? <><Equalizer size="xs" />Saving…</> : "Dismiss"}
        </Button>
      </div>
    </div>
  );
}

function Decided({ review }: { review: NonNullable<SnapshotCheckData["review"]> }) {
  const accepted = review.decision === "accept";
  const marked = review.runs_marked ?? [];
  return (
    <Alert data-testid="decided">
      <AlertDescription>
        <p className="font-medium">
          {accepted ? "Accepted" : "Dismissed"} · {formatTimestamp(review.decided_at)}
        </p>
        {review.note && <p>Note: {review.note}</p>}
        {accepted && (
          <p>
            {marked.length === 0
              ? "No finished run cites this policy, so no run was marked."
              : `${marked.length} run${marked.length === 1 ? "" : "s"} marked "needs recheck".`}
          </p>
        )}
      </AlertDescription>
    </Alert>
  );
}

const MAX_SHOWN = 3;

// A change the model judged relevant: its summary, the word diffs and the human decision.
export function ChangeCard({
  snapshot, onReview,
}: {
  snapshot: SnapshotCheckData;
  onReview: (file: string, decision: Decision, note: string) => Promise<string | null>;
}) {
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
          <Badge key={topic} variant="secondary">{TOPIC_LABELS[topic]}</Badge>
        ))}
        <Badge variant="outline">Confidence: {assessment.confidence}</Badge>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-col gap-1 text-base">
          <p className="font-medium">What the model sees</p>
          <p data-testid="change-summary">{assessment.summary}</p>
          <p className="text-muted-foreground">Why it matters: {assessment.reasoning}</p>
          <p className="text-base text-muted-foreground">
            Written by a model from the differences only; it can be wrong. Not legal advice.
            {url && (
              <>
                {" "}
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-4"
                >
                  Open the live page
                </a>
              </>
            )}
          </p>
        </div>
        <ul className="flex flex-col gap-3">
          {changes.slice(0, MAX_SHOWN).map((change, i) => (
            <li key={i} className="neon-box flex flex-col gap-1 rounded-md p-3">
              <span className="text-sm text-muted-foreground">
                {change.section} · {change.kind === "removed" ? "no similar text on the page" : "changed"}
              </span>
              <WordDiff diff={change.diff} />
            </li>
          ))}
        </ul>
        {(changes.length > MAX_SHOWN || omitted > 0) && (
          <details className="text-base">
            <summary className="cursor-pointer">
              {changes.length > MAX_SHOWN ? `${changes.length - MAX_SHOWN} more passages` : "More passages"}
              {omitted > 0 ? ` (+${omitted} not stored)` : ""}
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
