import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi, wavFile } from "./fake-api";
import { audioFile, signIn } from "./helpers";
import { msg } from "./i18n-helpers";

// AUDIO_MODE=check: the track form on the start page takes the audio too. It is sent once the
// run exists (the job needs the run) and the run page shows the job; the run page's own upload
// card stays for a run without audio and for a refused upload.
const SLOW = { timeout: 15_000 }; // two polls of the job plus the render

async function fillAndSend(page: Page, withAudio: boolean) {
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  if (withAudio) await page.locator("#track-audio").setInputFiles(audioFile(wavFile()));
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
}

test("with stage A2 on, the form says that excerpts go to the recognition service", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { recognized: true } });
  await signIn(page);
  const section = page.getByTestId("audio-section");
  await expect(section).toContainText(msg("en", "trackForm", "audio.checkDescriptionExcerpts"));
  await expect(section).toContainText("Three 12-second excerpts are sent to");
  await expect(section).not.toContainText("never the audio");
});

test("the form takes the audio in check mode and the run page shows its job", async ({ page }) => {
  const api = await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await signIn(page);
  const section = page.getByTestId("audio-section");
  await expect(section).toContainText("Audio file (optional)");
  await expect(section).toContainText(msg("en", "trackForm", "audio.checkDescription"));
  await page.locator("#track-audio").setInputFiles(audioFile(wavFile()));
  await expect(section.locator("audio")).toHaveCount(1); // played from the browser, not uploaded

  await page.getByRole("button", { name: "Load example" }).click();
  await page.locator("#track-audio").setInputFiles(audioFile(wavFile()));
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);

  expect(api.audioJobs.uploads()).toBe(1); // sent once, after the run was created
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);
  await expect(page.getByTestId("audio-upload")).toHaveCount(0); // one check per run
});

test("without a file the form sends no audio and the run page still offers the upload", async ({ page }) => {
  const api = await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await fillAndSend(page, false);
  expect(api.audioJobs.uploads()).toBe(0);
  await expect(page.getByTestId("audio-upload")).toContainText("Check the audio");
});

test("a refused upload from the form waits on the run page with its file and the reason", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { busy: true } });
  await fillAndSend(page, true);
  const card = page.getByTestId("audio-upload");
  await expect(card).toContainText("Another track is being analysed. Please try again in 60 seconds.");
  await page.getByRole("button", { name: "Check audio" }).click(); // the form's file is kept
  await expect(page.getByTestId("audio-check")).toBeVisible();
});

test("the check-mode audio text is there in German and Korean", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await signIn(page);
  for (const locale of ["de", "ko"] as const) {
    await page.goto(`/${locale}`);
    await expect(page.getByTestId("audio-section")).toContainText(
      msg(locale, "trackForm", "audio.checkDescription"),
    );
  }
});
