import { expect, test } from "@playwright/test";

import { setupFakeApi, wavFile, type FakeApi } from "./fake-api";
import { audioFile, menu, signIn, visitOtherPages } from "./helpers";

let api: FakeApi;
test.beforeEach(async ({ page }) => {
  api = await setupFakeApi(page);
});

async function fillDraft(page: import("@playwright/test").Page) {
  await page.locator("#title").fill("My Draft Title");
  await page.locator("#artist").fill("My Draft Artist");
  await page.getByRole("checkbox", { name: "This track is a remix" }).check();
  await page.getByRole("checkbox", { name: "Spotify" }).check();
}

async function expectDraft(page: import("@playwright/test").Page) {
  await expect(page.locator("#title")).toHaveValue("My Draft Title");
  await expect(page.locator("#artist")).toHaveValue("My Draft Artist");
  await expect(page.getByRole("checkbox", { name: "This track is a remix" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Spotify" })).toBeChecked();
}

test("the form is still filled after visiting other pages and coming back", async ({ page }) => {
  await signIn(page);
  await fillDraft(page);
  await visitOtherPages(page);
  await menu(page, "Home");
  await expectDraft(page);
});

test("the form is still filled after a reload", async ({ page }) => {
  await signIn(page);
  await fillDraft(page);
  await page.reload();
  await expectDraft(page);
});

test("the form is still filled when the page was left by the browser's back button", async ({ page }) => {
  await signIn(page);
  await fillDraft(page);
  await menu(page, "History");
  await page.waitForURL("**/history");
  await page.goBack();
  await expectDraft(page);
});

test("an audio file is not kept: the form says so and asks for it again", async ({ page }) => {
  await signIn(page);
  await fillDraft(page);
  await page.locator("#track-audio").setInputFiles(audioFile(wavFile(), "my-song.wav"));
  await expect(page.getByTestId("audio-player")).toBeVisible();
  await page.reload();
  await expectDraft(page);
  await expect(page.getByTestId("audio-draft-note")).toContainText("my-song.wav");
  await expect(page.getByTestId("audio-draft-note")).toContainText("pick it again");
  await expect(page.getByTestId("audio-player")).toHaveCount(0);
});

test("Clear form empties the form and the draft", async ({ page }) => {
  await signIn(page);
  await fillDraft(page);
  await page.getByRole("button", { name: "Clear form" }).click();
  await expect(page.locator("#title")).toHaveValue("");
  await page.reload();
  await expect(page.locator("#title")).toHaveValue("");
  await expect(page.getByRole("checkbox", { name: "Spotify" })).not.toBeChecked();
});

test("a sent form is gone: back on the home page it is empty and can be used", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Load example" }).click();
  await page.getByRole("button", { name: "Check track" }).click();
  await page.waitForURL(/\/runs\/run1$/);
  expect(api.runsCreated()).toBe(1);
  await menu(page, "Home");
  await expect(page.locator("#title")).toHaveValue("");
  await expect(page.getByRole("button", { name: "Check track" })).toBeEnabled();
  await page.reload();
  await expect(page.locator("#title")).toHaveValue("");
});

test("a damaged draft in storage does not break the form", async ({ page }) => {
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("seeded")) {
      sessionStorage.setItem("seeded", "1");
      sessionStorage.setItem(
        "track-draft",
        JSON.stringify({
          values: { title: "Kept", ai_tool: "not-a-tool", target_platforms: ["spotify", "nope", 3] },
          audio: "wrong",
        }),
      );
    }
  });
  await signIn(page);
  await expect(page.locator("#title")).toHaveValue("Kept");
  await expect(page.getByRole("checkbox", { name: "Spotify" })).toBeChecked();
  await expect(page.getByTestId("audio-draft-note")).toHaveCount(0);
  await page.getByRole("button", { name: "Check track" }).click(); // shows the field errors
  await expect(page.locator("#title")).toBeVisible();
});
