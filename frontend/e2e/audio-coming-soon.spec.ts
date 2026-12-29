import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { signIn } from "./helpers";
import { msg } from "./i18n-helpers";

// AUDIO_MODE=off: the form shows what is coming, but nothing can be picked or sent.
test("with audio off the form announces the audio check, disabled", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioOff: true });
  await signIn(page);
  for (const [locale, path] of [["en", "/"], ["de", "/de"], ["ko", "/ko"]] as const) {
    await page.goto(path);
    const section = page.getByTestId("audio-coming-soon");
    await expect(section).toContainText(msg(locale, "trackForm", "audio.comingSoon.badge"));
    await expect(section).toContainText(msg(locale, "trackForm", "audio.comingSoon.description"));
    await expect(section.getByRole("button")).toBeDisabled();
    await expect(page.locator("#track-audio")).toHaveCount(0);
  }
});

test("with audio off a check still runs, without any audio request", async ({ page }) => {
  const api = await setupFakeApi(page, undefined, undefined, { audioOff: true });
  const audioCalls: string[] = [];
  page.on("request", (request) => {
    if (/\/runs\/[^/]+\/audio/.test(request.url())) audioCalls.push(request.url());
  });
  await signIn(page);
  await expect(page.getByTestId("audio-coming-soon")).toBeVisible();
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  expect(api.runsCreated()).toBe(1);
  await expect(page.getByTestId("audio-upload")).toHaveCount(0);
  expect(audioCalls).toEqual([]);
});

test("with audio on there is an upload and no announcement", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page);
  await expect(page.locator("#track-audio")).toBeVisible();
  await expect(page.getByTestId("audio-coming-soon")).toHaveCount(0);
});
