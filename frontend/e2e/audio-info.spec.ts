import { expect, test } from "@playwright/test";

import { setupFakeApi, wavFile } from "./fake-api";
import { audioFile, signIn, visitOtherPages } from "./helpers";

// The backend stores what it read from the file (not the file) with the run, so the run page
// shows it on every visit. Only the player needs the file again.
test("the run page shows the stored audio info again and asks for the file to play it", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.locator("#track-audio").setInputFiles(audioFile(wavFile()));
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  expect(api.audioReads()).toBe(1);

  const card = page.getByTestId("audio-file");
  await expect(card).toContainText("WAV");
  await expect(card.getByTestId("audio-player")).toBeVisible(); // the tab that picked the file

  // another visit (a reload forgets the file; the stored info is still there)
  await page.reload();
  await expect(card).toContainText("WAV");
  await expect(card).toContainText("0:02");
  await expect(card.getByTestId("audio-player")).toHaveCount(0);
  await expect(card.getByTestId("audio-again")).toContainText("needs the file again");

  // pick it again: it plays from the browser, nothing is uploaded
  await card.locator("#audio-again").setInputFiles(audioFile(wavFile()));
  await expect(card.getByTestId("audio-player")).toBeVisible();
  await expect(card.getByTestId("audio-again-differs")).toHaveCount(0);
  expect(api.audioReads()).toBe(1);
});

test("a different file is played but flagged as a different size", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.locator("#track-audio").setInputFiles(audioFile(wavFile()));
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await page.reload();
  await page.locator("#audio-again").setInputFiles(audioFile(wavFile(1), "other.wav"));
  await expect(page.getByTestId("audio-again-differs")).toBeVisible();
  await expect(page.getByTestId("audio-player")).toBeVisible();
});

test("leaving the run page and coming back keeps the audio info", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.locator("#track-audio").setInputFiles(audioFile(wavFile()));
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  await visitOtherPages(page);
  await page.goto("/runs/run1");
  await expect(page.getByTestId("audio-file")).toContainText("WAV");
});
