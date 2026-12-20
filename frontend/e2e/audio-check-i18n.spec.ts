import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi, wavFile } from "./fake-api";
import { audioFile, signInAs } from "./helpers";
import { msg, url, type Locale } from "./i18n-helpers";

// The audio check card (AUDIO_MODE=check) in German and Korean: every text of the upload card
// and of the finished card comes from messages/<locale>/audio.json, none stays English.
const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const SLOW = { timeout: 15_000 };
const audio = (locale: Locale, key: string) => msg(locale, "audio", key);

// English phrases of the card that must not show up in another language.
const ENGLISH = [
  "Audio check", "Matching passages", "Strong match", "Hints to listen to", "Source:",
  "Not available", "Waiting", "AI-music detector", "Similar sound", "Cover and harmony",
  "chord progression",
];

// A run for the fake API (the form of the track is tested elsewhere): create it by the API.
async function seedRun(page: Page) {
  await page.evaluate(async (api) => {
    const body = JSON.stringify({
      title: "Draft Song", artist: "Test Artist", target_platforms: ["spotify"], ai_tool: "suno",
    });
    await fetch(`${api}/runs`, {
      method: "POST", body, credentials: "include", headers: { "content-type": "application/json" },
    });
  }, API);
}

for (const locale of ["de", "ko"] as const) {
  test(`${locale}: the upload card and the finished audio check are in the language`, async ({ page }) => {
    await setupFakeApi(page, undefined, undefined, { audioCheck: { coverMelody: true } });
    await signInAs(page, locale);
    await seedRun(page);
    await page.goto(url(locale, "/runs/run1"));

    const upload = page.getByTestId("audio-upload");
    await expect(upload).toContainText(audio(locale, "upload.check.title"));
    await page.locator("#audio-file").setInputFiles(audioFile(wavFile()));
    await page.getByRole("button", { name: audio(locale, "upload.check.action"), exact: true }).click();

    const card = page.getByTestId("audio-check");
    await expect(card).toHaveAttribute("data-status", "done", SLOW);
    await expect(card).toContainText(audio(locale, "check.title"));
    for (const stage of ["A", "B", "F", "G", "D"]) {
      await expect(page.getByTestId(`audio-stage-${stage}`)).toContainText(
        audio(locale, `check.stages.${stage}.title`),
      );
    }
    await expect(page.getByTestId("audio-detector-answer")).toHaveText(
      audio(locale, "check.detector.flagged"),
    );
    const cover = page.getByTestId("audio-stage-D");
    await expect(cover).toContainText(audio(locale, "check.stages.D.about"));
    await expect(cover).toContainText(audio(locale, "check.cover.medium"));
    await expect(cover.getByTestId("audio-cover-melody")).toHaveText(
      audio(locale, "check.cover.melody").replace("{score}", "3.4"),
    );
    await expect(cover.getByTestId("audio-cover-limits")).toHaveText(audio(locale, "check.cover.limits"));
    await expect(cover.getByTestId("audio-band")).toHaveAttribute(
      "aria-label",
      audio(locale, "check.scoreLabel.cover")
        .replace("{band}", audio(locale, "hint.band.medium")).replace("{score}", "7.2"),
    );
    await expect(page.getByTestId("audio-note")).toHaveText(audio(locale, "check.note"));
    await expect(page.getByTestId("audio-band").first()).toHaveText(
      new RegExp(`^${audio(locale, "hint.band.high")} · 60$`),
    );
    const text = await card.innerText();
    for (const phrase of ENGLISH) expect(text, phrase).not.toContain(phrase);
  });
}
