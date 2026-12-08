import type { components } from "@/lib/api-types";

type CheckResult = components["schemas"]["CheckResult"];

// The AI tool's license is the first limit: when it does not allow earning money, no platform
// can change that. This is the model's own answer for the license check (monetization), read as
// it is; nothing is derived from the text.
export const blocksMonetization = (result: CheckResult): boolean =>
  result.check === "license" && result.monetization === "not_allowed";

export function blockingLicense(checks: CheckResult[]): CheckResult | null {
  return checks.find(blocksMonetization) ?? null;
}
