// The structure of the help page (/help), for a musician who has never used the app. The text is
// in messages/<locale>/help.json (namespace `help`); this file lists the keys in display order.
// The content comes from the novice review (docs/reviews/2026-12-08-novice-ux.md). Statements the
// review could not verify (what a check costs and who pays, how long it takes, how long traces
// are kept, where each platform wants the upload text) are left out until their wording is decided.

export const HELP_STEPS = ["describe", "check", "decide", "upload"] as const;

export const HELP_RESULTS = [
  "allowed", "conditional", "notAllowed", "unclear", "monetization", "requiredActions", "conditions",
] as const;

export const HELP_FAQ = [
  "legalAdvice", "audio", "accessCode", "whoSees", "approve", "override", "reject", "unclear",
  "licenseBlock", "uploadPack", "album", "rules",
] as const;

export const HELP_GLOSSARY = [
  "aiPersona", "allowedWithConditions", "approve", "catalog", "composition", "contentId",
  "disclosure", "distributor", "draftReport", "instrumental", "monetization", "officialDownload",
  "override", "plan", "policySnapshot", "policyWatcher", "remix", "requiredAction", "run",
  "unclear", "uploadPack", "voiceClone", "ypp",
] as const;
