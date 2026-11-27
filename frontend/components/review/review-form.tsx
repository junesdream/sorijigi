"use client";

import { useState } from "react";

import { CheckDecision } from "@/components/review/check-decision";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { REVIEW_LIMITS } from "@/lib/api-limits";
import type { components } from "@/lib/api-types";
import {
  initialChoices, overridesWithoutReason, toDecision, type Choices, type Platform,
} from "@/lib/review-decision";
import { submitReview } from "@/lib/submit-review";

type Report = components["schemas"]["Report"];

// The review of a draft report: accept or override every platform verdict, then submit once.
// POST /review finishes the run in the backend, so afterwards the page only reloads the run.
export function ReviewForm({
  runId, report, reviewError, onSubmitted,
}: {
  runId: string;
  report: Report;
  reviewError?: string | null;
  onSubmitted: () => Promise<void>;
}) {
  const [choices, setChoices] = useState<Choices>(() => initialChoices(report));
  const [comment, setComment] = useState("");
  const [missing, setMissing] = useState<Platform[]>([]);
  const [alert, setAlert] = useState<string | null>(reviewError ?? null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    const withoutReason = overridesWithoutReason(choices);
    setMissing(withoutReason);
    if (withoutReason.length > 0) return;
    setAlert(null);
    setBusy(true);
    const result = await submitReview(runId, toDecision(choices, comment));
    if (result.kind === "done" || result.reload) await onSubmitted(); // 409: show the real state
    if (result.kind === "error") {
      setAlert(result.message);
      setBusy(false);
    }
  }

  const platformChecks = (report.checks ?? []).filter((result) => result.check !== "license");
  return (
    <Card className="w-full" data-testid="review-form">
      <CardHeader>
        <CardTitle>Your review</CardTitle>
        <CardDescription>
          Accept each platform verdict or override it with a reason. The AI tool license is
          shown for reference and cannot be overridden.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {alert && (
          <Alert variant="destructive">
            <AlertDescription>{alert}</AlertDescription>
          </Alert>
        )}
        {platformChecks.map((result) => {
          const platform = result.check as Platform;
          const choice = choices[platform];
          if (!choice) return null;
          return (
            <CheckDecision
              key={platform}
              result={result}
              choice={choice}
              reasonMissing={missing.includes(platform)}
              onChange={(next) => setChoices((current) => ({ ...current, [platform]: next }))}
            />
          );
        })}
        <div className="flex flex-col gap-2">
          <Label htmlFor="review-comment">Comment (optional)</Label>
          <Textarea
            id="review-comment"
            rows={3}
            maxLength={REVIEW_LIMITS.commentMax}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </div>
        <Button onClick={submit} disabled={busy} className="self-start">
          {busy ? "Submitting…" : "Submit review"}
        </Button>
      </CardContent>
    </Card>
  );
}
