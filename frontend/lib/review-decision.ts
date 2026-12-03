import type { components } from "@/lib/api-types";
import { VERDICT_LABELS } from "@/lib/labels";

type S = components["schemas"];
export type ReviewDecision = S["ReviewDecision"];
export type Platform = S["Platform"];
export type Verdict = S["Verdict"];

// What the reviewer chose for one platform check. The AI tool license cannot be overridden
// (the API only accepts platforms), so it has no entry.
export type CheckChoice = { override: boolean; verdict: Verdict; note: string };
export type Choices = Partial<Record<Platform, CheckChoice>>;

type CheckResult = S["CheckResult"];

export const VERDICTS = Object.keys(VERDICT_LABELS) as Verdict[];

export function otherVerdicts(current: Verdict): Verdict[] {
  return VERDICTS.filter((verdict) => verdict !== current);
}

export function initialChoices(report: S["Report"]): Choices {
  const choices: Choices = {};
  for (const result of report.checks ?? []) {
    if (result.check === "license") continue;
    choices[result.check] = { override: false, verdict: otherVerdicts(result.verdict)[0], note: "" };
  }
  return choices;
}

// An override needs a reason (a rule of this form; the API treats the note as optional).
export function overridesWithoutReason(choices: Choices): Platform[] {
  return (Object.entries(choices) as [Platform, CheckChoice][])
    .filter(([, choice]) => choice.override && !choice.note.trim())
    .map(([platform]) => platform);
}

// Same rule as the API: overriding a verdict (action "edit") needs a reason in the comment, like
// a reject, on top of the note of each override.
export function hasOverrides(choices: Choices): boolean {
  return Object.values(choices).some((choice) => choice?.override);
}

// Checks that were stopped, failed or not run: their verdict is a placeholder ("unclear").
export function failedChecks(report: S["Report"]): CheckResult[] {
  return (report.checks ?? []).filter((result) => Boolean(result.error));
}

// Same rule as the API: approving needs a reason in the comment for every failed check that is
// not overridden (an override carries its own reason; the license cannot be overridden).
export function failedChecksNeedingReason(report: S["Report"], choices: Choices): CheckResult[] {
  return failedChecks(report).filter(
    (result) => result.check === "license" || !choices[result.check]?.override,
  );
}

// The run-level choice: approve (per platform accept or override) or reject the whole report.
export type ReviewMode = "approve" | "reject";

// Reject: the reason is the comment. Approve: no override -> "approve", at least one -> "edit"
// (the API refuses overrides with "approve").
export function toDecision(mode: ReviewMode, choices: Choices, comment: string): ReviewDecision {
  if (mode === "reject") return { action: "reject", overrides: [], comment: comment.trim() };
  const overrides = (Object.entries(choices) as [Platform, CheckChoice][])
    .filter(([, choice]) => choice.override)
    .map(([platform, choice]) => ({
      platform,
      verdict: choice.verdict,
      note: choice.note.trim(),
    }));
  return {
    action: overrides.length > 0 ? "edit" : "approve",
    overrides,
    comment: comment.trim() || null,
  };
}
