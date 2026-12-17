"use client";

import { useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";

import { CheckDecision } from "@/components/review/check-decision";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import { REVIEW_LIMITS } from "@/lib/api-limits";
import type { components } from "@/lib/api-types";
import {
  failedChecks, failedChecksNeedingReason, hasOverrides, initialChoices, overridesWithoutReason, toDecision,
  type Choices, type Platform, type ReviewMode,
} from "@/lib/review-decision";
import { submitReview, useReviewProblemText } from "@/lib/submit-review";
import { useLabels } from "@/lib/use-labels";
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
  const t = useTranslations("review.form");
  const labels = useLabels();
  const problemText = useReviewProblemText();
  const strong = (chunks: ReactNode) => (
    <strong className="font-medium text-foreground">{chunks}</strong>
  );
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
      setAlert(problemText(result.problem));
      setBusy(false);
    }
  }

  const platformChecks = (report.checks ?? []).filter((result) => result.check !== "license");
  const failed = failedChecks(report);
  return (
    <Card id="review" className="w-full scroll-mt-6" data-testid="review-form">
      <CardHeader>
        <CardTitle>{t("title")}</CardTitle>
        <CardDescription className="flex flex-col gap-2">
          <span>{t("intro")}</span>
          <ul className="list-disc pl-5">
            <li>{t.rich("approveHelp", { strong })}</li>
            <li>{t.rich("overrideHelp", { strong })}</li>
            <li>{t.rich("rejectHelp", { strong })}</li>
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
          aria-label={t("modeLabel")}
        >
          <div className="flex items-center gap-2">
            <RadioGroupItem value="approve" id="mode-approve" />
            <Label htmlFor="mode-approve" className="font-normal">{t("approve")}</Label>
          </div>
          <div className="flex items-center gap-2">
            <RadioGroupItem value="reject" id="mode-reject" />
            <Label htmlFor="mode-reject" className="font-normal">{t("reject")}</Label>
          </div>
        </RadioGroup>
        {mode === "approve" && failed.length > 0 && (
          <Alert data-testid="failed-checks-warning">
            <AlertTitle>{t("failedTitle")}</AlertTitle>
            <AlertDescription>
              <p>{t("failedBody")}</p>
              <ul className="mt-1 list-disc pl-5">
                {failed.map((result) => (
                  <li key={result.check}>
                    {t("failedItem", { check: labels.check(result.check), error: result.error ?? "" })}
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
              ? t("commentReject")
              : overriding
                ? t("commentOverride")
                : commentRequired
                  ? t("commentFailed")
                  : t("commentOptional")}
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
                ? t("commentMissingReject")
                : overriding
                  ? t("commentMissingOverride")
                  : t("commentMissingFailed")}
            </p>
          )}
        </div>
        <Button onClick={submit} disabled={busy} className="self-start">
          {busy ? <><Equalizer size="xs" />{t("submitting")}</> : t("submit")}
        </Button>
      </CardContent>
    </Card>
  );
}
