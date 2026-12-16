import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { VerdictBadge } from "@/components/verdict-badge";
import { REVIEW_LIMITS } from "@/lib/api-limits";
import type { components } from "@/lib/api-types";
import { checkLabel, VERDICT_LABELS } from "@/lib/labels";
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
  const name = `decision-${result.check}`;
  return (
    <div className="neon-box flex flex-col gap-3 rounded-lg p-4" data-decision={result.check}>
      <div className="flex items-center gap-2">
        <span className="flex-1 font-medium">{checkLabel(result.check)}</span>
        <VerdictBadge verdict={result.verdict} />
      </div>
      <RadioGroup
        value={choice.override ? "override" : "accept"}
        onValueChange={(value) => onChange({ ...choice, override: value === "override" })}
        className="flex gap-6"
      >
        <div className="flex items-center gap-2">
          <RadioGroupItem value="accept" id={`${name}-accept`} />
          <Label htmlFor={`${name}-accept`} className="font-normal">Accept</Label>
        </div>
        <div className="flex items-center gap-2">
          <RadioGroupItem value="override" id={`${name}-override`} />
          <Label htmlFor={`${name}-override`} className="font-normal">Override</Label>
        </div>
      </RadioGroup>
      {choice.override && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-2">
            <Label htmlFor={`${name}-verdict`}>New verdict</Label>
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
                    {VERDICT_LABELS[verdict]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={`${name}-reason`}>Reason (required)</Label>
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
                Please give a reason for the override.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
