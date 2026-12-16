"use client";

import { useState } from "react";

import { CheckDecision } from "@/components/review/check-decision";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import { REVIEW_LIMITS } from "@/lib/api-limits";
import type { components } from "@/lib/api-types";
import { checkLabel } from "@/lib/labels";
import {
  failedChecks, failedChecksNeedingReason, hasOverrides, initialChoices, overridesWithoutReason, toDecision,
  type Choices, type Platform, type ReviewMode,
} from "@/lib/review-decision";
import { submitReview } from "@/lib/submit-review";
import { Equalizer } from "@/components/equalizer";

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
  const [mode, setMode] = useState<ReviewMode>("approve");
  const [commentMissing, setCommentMissing] = useState(false);
  const [choices, setChoices] = useState<Choices>(() => initialChoices(report));
  const [comment, setComment] = useState("");
  const [missing, setMissing] = useState<Platform[]>([]);
  const [alert, setAlert] = useState<string | null>(reviewError ?? null);
  const [busy, setBusy] = useState(false);

  // The comment is required to reject, to override a verdict, and to approve while a check did
  // not finish (same rules as the API).
  const overriding = mode === "approve" && hasOverrides(choices);
  const commentRequired =
    mode === "reject" ||
    overriding ||
    (mode === "approve" && failedChecksNeedingReason(report, choices).length > 0);

  async function submit() {
    const withoutReason = mode === "approve" ? overridesWithoutReason(choices) : [];
    const noComment = commentRequired && !comment.trim();
    setMissing(withoutReason);
    setCommentMissing(noComment);
    if (withoutReason.length > 0 || noComment) return;
    setAlert(null);
    setBusy(true);
    const result = await submitReview(runId, toDecision(mode, choices, comment));
    if (result.kind === "done" || result.reload) await onSubmitted(); // 409: show the real state
    if (result.kind === "error") {
      setAlert(result.message);
      setBusy(false);
    }
  }

  const platformChecks = (report.checks ?? []).filter((result) => result.check !== "license");
  const failed = failedChecks(report);
  return (
    <Card id="review" className="w-full scroll-mt-6" data-testid="review-form">
      <CardHeader>
        <CardTitle>Your review</CardTitle>
        <CardDescription className="flex flex-col gap-2">
          <span>You are the reviewer: the agent only drafts, you decide.</span>
          <ul className="list-disc pl-5">
            <li>
              <strong className="font-medium text-foreground">Approve</strong>: you accept the
              report. It becomes final and you can prepare the upload pack.
            </li>
            <li>
              <strong className="font-medium text-foreground">Override</strong>: change one
              platform&apos;s answer, with a reason. The AI tool license cannot be changed.
            </li>
            <li>
              <strong className="font-medium text-foreground">Reject</strong>: you do not accept
              the report. It is marked rejected and has no upload pack.
            </li>
          </ul>
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {alert && (
          <Alert variant="destructive">
            <AlertDescription>{alert}</AlertDescription>
          </Alert>
        )}
        <RadioGroup
          value={mode}
          onValueChange={(value) => setMode(value as ReviewMode)}
          className="flex gap-6"
          aria-label="Decision for the whole report"
        >
          <div className="flex items-center gap-2">
            <RadioGroupItem value="approve" id="mode-approve" />
            <Label htmlFor="mode-approve" className="font-normal">Approve</Label>
          </div>
          <div className="flex items-center gap-2">
            <RadioGroupItem value="reject" id="mode-reject" />
            <Label htmlFor="mode-reject" className="font-normal">Reject</Label>
          </div>
        </RadioGroup>
        {mode === "approve" && failed.length > 0 && (
          <Alert data-testid="failed-checks-warning">
            <AlertTitle>Some checks did not finish</AlertTitle>
            <AlertDescription>
              <p>
                Their verdict is a placeholder (unclear), not a judgement of the policy text.
                Approving the report needs a reason in the comment.
              </p>
              <ul className="mt-1 list-disc pl-5">
                {failed.map((result) => (
                  <li key={result.check}>
                    {checkLabel(result.check)}: {result.error}
                  </li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        )}
        {mode === "approve" &&
          platformChecks.map((result) => {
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
          <Label htmlFor="review-comment">
            {mode === "reject"
              ? "Reason for rejecting (required)"
              : overriding
                ? "Comment on your override (required)"
                : commentRequired
                  ? "Reason for approving (required: a check did not finish)"
                  : "Comment (optional)"}
          </Label>
          <Textarea
            id="review-comment"
            rows={3}
            maxLength={REVIEW_LIMITS.commentMax}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            aria-invalid={commentMissing}
          />
          {commentMissing && (
            <p role="alert" className="text-base text-destructive">
              {mode === "reject"
                ? "Please give a reason for rejecting the report."
                : overriding
                  ? "Please add a comment on your override."
                  : "Please give a reason for approving although a check did not finish."}
            </p>
          )}
        </div>
        <Button onClick={submit} disabled={busy} className="self-start">
          {busy ? <><Equalizer size="xs" />Submitting…</> : "Submit review"}
        </Button>
      </CardContent>
    </Card>
  );
}
