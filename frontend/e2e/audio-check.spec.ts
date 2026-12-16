import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi, wavFile } from "./fake-api";
import { audioFile, signIn, visitOtherPages } from "./helpers";

// AUDIO_MODE=check: the upload starts a job, the card polls it and shows each stage as a hint
// with its source, time ranges and score band. The fake API moves the job on at every poll.
const SLOW = { timeout: 15_000 }; // two polls (1.5 s each) plus the render

async function startRun(page: Page) {
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
}

async function uploadAudio(page: Page) {
  await page.locator("#audio-file").setInputFiles(audioFile(wavFile()));
  await page.getByRole("button", { name: "Check audio" }).click();
}

test("an upload becomes a job whose stages show source, offsets and score bands", async ({ page }) => {
  const api = await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await startRun(page);
  await expect(page.getByTestId("audio-upload")).toContainText("Check the audio");

  await uploadAudio(page);

  const card = page.getByTestId("audio-check");
  await expect(card).toHaveAttribute("data-status", "queued"); // the job exists, nothing ran yet
  await expect(card).toHaveAttribute("data-status", "done", SLOW);
  expect(api.audioJobs.uploads()).toBe(1);
  await expect(page.getByTestId("audio-upload")).toHaveCount(0); // one check per run

  // A: switched off here, said plainly instead of an empty list
  await expect(page.getByTestId("audio-stage-A")).toContainText("Not available: AcoustID is switched off");

  // B: the reference, where it matches in the upload and in the reference, and the band
  const b = page.getByTestId("audio-stage-B");
  const rows = b.getByTestId("audio-hint-row");
  await expect(rows).toHaveCount(2);
  await expect(rows.first().getByRole("link", { name: "Drunk" })).toHaveAttribute(
    "href", "https://freemusicarchive.org/music/Chamomile/Drunk",
  );
  await expect(rows.first()).toContainText("Chamomile · CC-BY 3.0");
  await expect(rows.first().getByTestId("audio-range")).toHaveText(
    "Your file 0:10–1:10 matches 0:05–1:05 in the reference.",
  );
  await expect(rows.first().getByTestId("audio-band")).toHaveText("high · 60");
  await expect(rows.first()).toContainText("Strong match");
  await expect(rows.last().getByTestId("audio-band")).toHaveText("low · 12");
  await expect(rows.last()).toContainText("Weak match – could be chance.");
  await expect(b.getByTestId("audio-source")).toContainText("496 tracks · audfprint 3a1b2c3");

  // G: the style similarity
  const g = page.getByTestId("audio-stage-G");
  await expect(g.getByRole("link", { name: "Calm Waters" })).toBeVisible();
  await expect(g.getByTestId("audio-band")).toHaveText("medium · 0.82");

  // hints, not verdicts
  await expect(page.getByTestId("audio-note")).toContainText("does not show that a track is original");
  const link = rows.first().getByRole("link", { name: "Drunk" });
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", /noopener/);
});

test("the stored result is there again after a reload and after visiting other pages", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await startRun(page);
  await uploadAudio(page);
  const card = page.getByTestId("audio-check");
  await expect(card).toHaveAttribute("data-status", "done", SLOW);

  await page.reload();
  await expect(card).toHaveAttribute("data-status", "done");
  await expect(card.getByTestId("audio-hint-row")).toHaveCount(3);

  await visitOtherPages(page);
  await page.goto("/runs/run1");
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done");
});

test("a job that broke keeps its finished stages and the upload can be tried again", async ({ page }) => {
  const api = await setupFakeApi(page, undefined, undefined, { audioCheck: { failFirst: true } });
  await startRun(page);
  await uploadAudio(page);

  const card = page.getByTestId("audio-check");
  await expect(card).toHaveAttribute("data-status", "failed", SLOW);
  await expect(page.getByTestId("audio-job-error")).toContainText("The audio check failed.");
  await expect(page.getByTestId("audio-stage-A")).toContainText("Not available");
  await expect(page.getByTestId("audio-stage-B")).toContainText("Not run");
  await expect(page.getByTestId("audio-upload")).toBeVisible(); // a failed job can be followed

  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);
  expect(api.audioJobs.uploads()).toBe(2);
  await expect(page.getByTestId("audio-job-error")).toHaveCount(0);
});

test("a busy server says when to try again and keeps the form", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { busy: true } });
  await startRun(page);

  await uploadAudio(page);

  await expect(page.getByTestId("audio-upload")).toContainText(
    "Another track is being analysed. Please try again in 60 seconds.",
  );
  await expect(page.getByTestId("audio-check")).toHaveCount(0);
  await page.getByRole("button", { name: "Check audio" }).click(); // the file is still chosen
  await expect(page.getByTestId("audio-check")).toBeVisible();
});

test("the card does not overflow the page", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);

  const overflows = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflows).toBe(false);
});
