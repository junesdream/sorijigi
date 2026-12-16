"use client";

import { useTranslations } from "next-intl";

import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { VerdictBadge } from "@/components/verdict-badge";
import { REVIEW_LIMITS } from "@/lib/api-limits";
import type { components } from "@/lib/api-types";
import { useLabels } from "@/lib/use-labels";
import { otherVerdicts, type CheckChoice, type Verdict } from "@/lib/review-decision";

type CheckResult = components["schemas"]["CheckResult"];

// Accept or override the verdict of one platform check.
export function CheckDecision({
  result, choice, reasonMissing, onChange,
}: {
  result: CheckResult;
  choice: CheckChoice;
  reasonMissing: boolean;
  onChange: (choice: CheckChoice) => void;
}) {
  const t = useTranslations("review.decision");
  const labels = useLabels();
  const name = `decision-${result.check}`;
  return (
    <div className="neon-box flex flex-col gap-3 rounded-lg p-4" data-decision={result.check}>
      <div className="flex items-center gap-2">
        <span className="flex-1 font-medium">{labels.check(result.check)}</span>
        <VerdictBadge verdict={result.verdict} />
      </div>
      <RadioGroup
        value={choice.override ? "override" : "accept"}
        onValueChange={(value) => onChange({ ...choice, override: value === "override" })}
        className="flex gap-6"
      >
        <div className="flex items-center gap-2">
          <RadioGroupItem value="accept" id={`${name}-accept`} />
          <Label htmlFor={`${name}-accept`} className="font-normal">{t("accept")}</Label>
        </div>
        <div className="flex items-center gap-2">
          <RadioGroupItem value="override" id={`${name}-override`} />
          <Label htmlFor={`${name}-override`} className="font-normal">{t("override")}</Label>
        </div>
      </RadioGroup>
      {choice.override && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-2">
            <Label htmlFor={`${name}-verdict`}>{t("newVerdict")}</Label>
            <Select
              value={choice.verdict}
              onValueChange={(verdict) => onChange({ ...choice, verdict: verdict as Verdict })}
            >
              <SelectTrigger id={`${name}-verdict`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {otherVerdicts(result.verdict).map((verdict) => (
                  <SelectItem key={verdict} value={verdict}>
                    {labels.verdict(verdict)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={`${name}-reason`}>{t("reason")}</Label>
            <Textarea
              id={`${name}-reason`}
              rows={2}
              maxLength={REVIEW_LIMITS.overrideNoteMax}
              value={choice.note}
              onChange={(event) => onChange({ ...choice, note: event.target.value })}
              aria-invalid={reasonMissing}
            />
            {reasonMissing && (
              <p role="alert" className="text-base text-destructive">
                {t("reasonMissing")}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
