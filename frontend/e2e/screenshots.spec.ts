import path from "node:path";

import { test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";

// Makes the screenshots of the README (docs/images/): not a test, it only runs with
//   SCREENSHOTS=1 npx playwright test e2e/screenshots.spec.ts --project=desktop
// The fake API serves example data (no model, no policy quotes): every text says so.
const OUT = path.join(process.cwd(), "..", "docs", "images");
const PLATFORMS = ["youtube_channel", "youtube_music_cid", "spotify", "apple_music", "deezer", "soundcloud"];

const EXAMPLE_NOTE = (name: string) =>
  `Example data for ${name}. In the real app this is the model's answer, with quotes from the policy.`;

function result(check: string, fields: Record<string, unknown>) {
  return {
    check, verdict: "allowed", obligations: [], monetization: "allowed", monetization_note: "",
    monetization_conditions: [], intended_monetization: true, reasoning: EXAMPLE_NOTE(check),
    evidence: [{
      source: "Example policy", file: "example_policy.md", url: "https://example.com/policy",
      quote: "An example sentence that stands in for a quote from a policy snapshot.", as_of: "2026-12-01",
    }],
    overridden_by_human: false, ...fields,
  };
}

const CHECKS = [
  result("license", {
    verdict: "allowed_with_conditions", monetization: "conditional",
    obligations: ["Keep the receipt of the paid plan."],
    monetization_conditions: ["The track was made on a paid plan."],
  }),
  result("youtube_channel", { verdict: "allowed_with_conditions", obligations: ["Tick the AI-content label."] }),
  result("youtube_music_cid", { verdict: "unclear", monetization: "unclear" }),
  result("spotify", {
    verdict: "allowed_with_conditions", monetization: "conditional",
    obligations: ["Tell the distributor which parts are AI-made.", "Do not copy a real artist's voice."],
    monetization_conditions: ["Release through a distributor."],
  }),
  result("apple_music", { verdict: "allowed_with_conditions", obligations: ["Add the AI disclosure at upload."] }),
  result("deezer", { verdict: "not_allowed", monetization: "not_allowed", obligations: ["Remove the cloned voice."] }),
  result("soundcloud", { verdict: "allowed" }),
];

const USAGE = [
  ["license_check", 31.4, 0.021], ["youtube_channel", 47.2, 0.034], ["youtube_music_cid", 52.9, 0.039],
  ["spotify", 38.1, 0.028], ["apple_music", 29.7, 0.022], ["deezer", 44.3, 0.031],
  ["soundcloud", 26.5, 0.019],
].map(([node, duration_s, cost_usd]) => ({ node, tokens_in: 9000, tokens_out: 1400, cost_usd, duration_s }));

const REPORT = {
  track: {
    title: "Midnight Drive", artist: "Nova Lane", ai_tool: "suno", plan_at_generation: "pro",
    distributor: "none", is_remix: false, voice_clone_of_other_person: false,
    artist_is_ai_persona: false, target_platforms: PLATFORMS, monetize: true, notes: "",
  },
  checks: CHECKS, policy_as_of: {}, errors: [], usage: USAGE, total_tokens_in: 63000,
  total_tokens_out: 9800, total_cost_usd: 0.194, cost_complete: true,
  disclaimer: "Not legal advice.", status: "approved", reviewed_at: "2026-12-08T09:30:00Z",
};

const DRAFT = {
  title: "Midnight Drive", artist: "Nova Lane", ai_tool: "suno", ai_tool_other_name: "",
  plan_at_generation: "pro", official_download: "yes", distributor: "none", is_remix: false,
  ai_parts: ["composition", "instrumental"], human_parts: ["lyrics", "vocals"],
  voice_clone_of_other_person: false, artist_is_ai_persona: false, target_platforms: PLATFORMS,
  monetize: true, notes: "Lyrics and vocals are my own. The chorus was rewritten by me.",
};

test("README screenshots", async ({ page }, info) => {
  test.skip(!process.env.SCREENSHOTS || info.project.name !== "desktop", "only with SCREENSHOTS=1");
  await setupFakeApi(page, REPORT);
  await page.setViewportSize({ width: 1280, height: 1250 });
  await signIn(page);
  // a draft that differs from the example, so no "example data" notice is in the picture
  await page.evaluate((draft) => sessionStorage.setItem("track-draft", JSON.stringify({ values: draft, audio: null })), DRAFT);
  await page.reload();
  const hideDevToast = () => page.addStyleTag({ content: "nextjs-portal { display: none !important; }" });
  await hideDevToast();
  await page.locator("#title").waitFor();
  await page.screenshot({ path: path.join(OUT, "form.png") });

  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await page.getByTestId("glance").waitFor();
  await hideDevToast();
  await page.locator(`[data-chart="todos"]`).scrollIntoViewIfNeeded();
  await page.waitForTimeout(1500); // screenshot script, not a test: let the chart bars finish growing
  await page.getByTestId("report").screenshot({ path: path.join(OUT, "report.png") });
});
