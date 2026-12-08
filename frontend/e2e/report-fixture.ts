// A finished report for the fake API: the AI tool license plus two platforms. Only the license
// monetization differs between tests (what the model answered, taken as it is).
type Monetization = "allowed" | "conditional" | "not_allowed" | "unclear";

const check = (name: string, fields: Record<string, unknown>) => ({
  check: name,
  verdict: "allowed_with_conditions",
  obligations: [],
  monetization: "allowed",
  monetization_note: "",
  monetization_conditions: [],
  intended_monetization: true,
  reasoning: `Reasoning for ${name}.`,
  evidence: [],
  overridden_by_human: false,
  ...fields,
});

export const LICENSE_REASON = "The free plan of the tool is for non-commercial use only.";

export function makeReport(licenseMonetization: Monetization) {
  const license = check("license", {
    monetization: licenseMonetization,
    monetization_note: licenseMonetization === "not_allowed" ? LICENSE_REASON : "Commercial use is fine.",
    // what the backend adds when it changes an answer: the page must not show it next to the reason
    ...(licenseMonetization === "not_allowed" ? { original_monetization: "allowed" } : {}),
    obligations: ["Keep the license receipt."],
  });
  const spotify = check("spotify", {
    monetization: "conditional",
    monetization_note: "Only with a distributor.",
    monetization_conditions: ["Use a distributor that accepts AI music."],
    obligations: ["Tell the distributor about the AI parts."],
  });
  const youtube = check("youtube_channel", { monetization: "allowed", verdict: "allowed" });
  return {
    track: {
      title: "Midnight Drive", artist: "Nova Lane", ai_tool: "suno", plan_at_generation: "free",
      distributor: "none", is_remix: false, voice_clone_of_other_person: false,
      artist_is_ai_persona: false, target_platforms: ["spotify", "youtube_channel"],
      monetize: true, notes: "",
    },
    checks: [license, spotify, youtube],
    policy_as_of: {},
    errors: [],
    usage: [],
    total_tokens_in: 0,
    total_tokens_out: 0,
    total_cost_usd: 0,
    cost_complete: true,
    disclaimer: "Not legal advice.",
    status: "approved",
  };
}

type Verdict = "allowed" | "allowed_with_conditions" | "not_allowed" | "unclear";

// A draft report (waiting for its review) for the bulk approval: the license, Spotify and
// YouTube with the verdicts given. `error` puts a failed-check message on one check.
export function makeDraftReport(spec: {
  license?: Monetization;
  verdicts?: Partial<Record<"license" | "spotify" | "youtube_channel", Verdict>>;
  platformMonetization?: Partial<Record<"spotify" | "youtube_channel", Monetization>>;
  monetize?: boolean; // does the person want to earn money (default yes)
  error?: "license" | "spotify" | "youtube_channel";
}) {
  const report = makeReport(spec.license ?? "allowed");
  const checks = report.checks.map((result) => {
    const name = result.check as "license" | "spotify" | "youtube_channel";
    return {
      ...result,
      verdict: spec.verdicts?.[name] ?? "allowed",
      monetization:
        name === "license" ? (spec.license ?? "allowed") : (spec.platformMonetization?.[name] ?? "allowed"),
      monetization_conditions: [],
      obligations: [],
      original_monetization: undefined,
      error: spec.error === name ? "The check stopped: a fixed error text." : undefined,
    };
  });
  const track = { ...report.track, monetize: spec.monetize ?? true };
  return { ...report, track, checks, status: "draft" };
}
