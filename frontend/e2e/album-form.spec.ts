import { readFile } from "node:fs/promises";

import { expect, test, type Page } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { menu, openCsvUpload, signIn } from "./helpers";

const HEADER =
  "title,artist,ai_tool,ai_tool_other_name,plan_at_generation,official_download,distributor," +
  "ai_parts,human_parts,voice_clone_of_other_person,artist_is_ai_persona,target_platforms," +
  "monetize";

const track = (page: Page, n: number) => page.getByTestId("album-track").nth(n - 1);

async function choose(page: Page, trigger: string, option: string) {
  await page.locator(trigger).click();
  await page.getByRole("option", { name: option, exact: true }).click();
}

test("Load example album fills the form and says it is example data", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Load example album" }).click();
  await expect(page.getByTestId("example-notice")).toBeVisible();
  await expect(page.locator("#album-artist")).toHaveValue("Nova Lane");
  await expect(page.getByTestId("album-track")).toHaveCount(3);
  await expect(page.locator("#track-title-2")).toHaveValue("Glass Rain");
  // the second track has its own tool, so its fold is open from the start
  await expect(page.locator("#track-tool-2")).toContainText("Udio");
  await page.getByTestId("example-notice").getByRole("button", { name: "Clear form" }).click();
  await expect(page.getByTestId("album-track")).toHaveCount(1);
  await expect(page.locator("#album-artist")).toHaveValue("");
});

test("Check album sends the CSV that the form describes", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Load example album" }).click();
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  expect(api.catalogsCreated()).toBe(1);
  expect(api.catalogCsv()).toBe(
    [
      HEADER,
      // a tick is AI, no tick is human
      "Midnight Drive,Nova Lane,suno,,pro,true,none,composition|instrumental," +
        "vocals|lyrics|mixing_mastering|artwork,false,false,youtube_channel|spotify,true",
      // its own tool and plan
      "Glass Rain,Nova Lane,udio,,free,true,none,composition|instrumental|vocals," +
        "lyrics|mixing_mastering|artwork,false,false,youtube_channel|spotify,true",
      // nothing ticked: a fully human track, sent without the album's tool
      "Paper Boats,Nova Lane,none,,unknown,,none,," +
        "composition|instrumental|vocals|lyrics|mixing_mastering|artwork,false,false," +
        "youtube_channel|spotify,true",
      "",
    ].join("\n"),
  );
});

test("a form filled by hand: tool for the album, another tool for one track", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.locator("#album-artist").fill("Hand, Made");
  await page.getByRole("checkbox", { name: "The artist is an AI persona" }).click();
  await choose(page, "#album-ai-tool", "Suno");
  await choose(page, "#album-plan", "Pro");
  await choose(page, "#album-download", "No");
  await page.getByRole("checkbox", { name: "YouTube Music / Content ID" }).click();
  await choose(page, "#album-distributor", "Amuse");
  await page.getByRole("checkbox", { name: "I want to earn money with this album" }).click();

  await page.locator("#track-title-1").fill('First "Song"');
  await track(page, 1).getByRole("checkbox", { name: "Composition" }).click(); // not Instrumental
  await page.getByRole("button", { name: "Add track" }).click();
  await page.locator("#track-title-2").fill("Second");
  await track(page, 2).getByRole("checkbox", { name: "Artwork" }).click();
  await track(page, 2).getByRole("checkbox", { name: "Voice cloned from a real person" }).click();
  await track(page, 2).getByText("Different tool or plan for this track").click();
  await choose(page, "#track-tool-2", "Other AI tool");
  await page.locator("#track-tool-name-2").fill("Image Maker");

  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  expect(api.catalogCsv()).toBe(
    [
      HEADER,
      // quotes and commas are quoted; the distributor is sent because Content ID is chosen
      '"First ""Song""","Hand, Made",suno,,pro,false,amuse,composition,' +
        "instrumental|vocals|lyrics|mixing_mastering|artwork,false,true,youtube_music_cid,true",
      'Second,"Hand, Made",other,Image Maker,pro,false,amuse,artwork,' +
        "composition|instrumental|vocals|lyrics|mixing_mastering,true,true,youtube_music_cid,true",
      "",
    ].join("\n"),
  );
});

test("Download as CSV saves the file that Check album sends", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Load example album" }).click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download as CSV" }).click(),
  ]);
  expect(download.suggestedFilename()).toBe("album.csv");
  const saved = await readFile((await download.path()) as string, "utf8");
  expect(saved.split("\n")[0]).toBe(HEADER);
  expect(api.catalogsCreated()).toBe(0); // downloading creates nothing
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  expect(saved).toBe(api.catalogCsv());
});

test("Download as CSV on an incomplete form shows the problems and saves nothing", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  let downloads = 0;
  page.on("download", () => (downloads += 1));
  await page.getByRole("button", { name: "Download as CSV" }).click();
  await expect(page.getByText("Enter the artist.")).toBeVisible();
  expect(downloads).toBe(0);
});

test("an empty form says what is missing and sends nothing", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByText("Enter the artist.")).toBeVisible();
  await expect(page.getByText("Choose the AI tool (or No AI tool).")).toBeVisible();
  await expect(page.getByText("Choose at least one platform.")).toBeVisible();
  await expect(page.getByTestId("track-error")).toContainText("Enter a title.");
  expect(api.catalogsCreated()).toBe(0);
});

test("a ticked part needs an AI tool; unticking it fixes that", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.locator("#album-artist").fill("Artist");
  await choose(page, "#album-ai-tool", "No AI tool");
  await page.getByRole("checkbox", { name: "Spotify" }).click();
  await page.locator("#track-title-1").fill("Song");
  await track(page, 1).getByRole("checkbox", { name: "Composition" }).click();
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("track-error")).toContainText("no AI tool is chosen");
  expect(api.catalogsCreated()).toBe(0);
  await track(page, 1).getByRole("checkbox", { name: "Composition" }).click(); // human again
  await expect(page.getByTestId("track-error")).toHaveCount(0);
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  expect(api.catalogsCreated()).toBe(1);
});

test("tracks can be added and removed; the last one stays", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await expect(page.getByRole("button", { name: "Remove track 1" })).toBeDisabled();
  await page.getByRole("button", { name: "Add track" }).click();
  await expect(page.getByTestId("album-track")).toHaveCount(2);
  await page.locator("#track-title-2").fill("Second");
  await page.getByRole("button", { name: "Remove track 1" }).click();
  await expect(page.getByTestId("album-track")).toHaveCount(1);
  await expect(page.locator("#track-title-2")).toHaveValue("Second");
  await expect(page.getByRole("button", { name: "Remove track 1" })).toBeDisabled();
});

test("what was typed survives leaving the page and a reload", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.locator("#album-artist").fill("Draft Artist");
  await page.locator("#track-title-1").fill("Draft Title");
  await track(page, 1).getByRole("checkbox", { name: "Vocals" }).click();
  await menu(page, "History");
  await menu(page, "Catalog");
  await expect(page.locator("#album-artist")).toHaveValue("Draft Artist");
  await page.reload();
  await expect(page.locator("#track-title-1")).toHaveValue("Draft Title");
  await expect(track(page, 1).getByRole("checkbox", { name: "Vocals" })).toBeChecked();
});

test("the draft is gone once the catalog exists", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Load example album" }).click();
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  await page.getByRole("button", { name: "New catalog" }).click();
  await expect(page.locator("#album-artist")).toHaveValue("");
  await expect(page.getByTestId("album-track")).toHaveCount(1);
});

test("a rejected album shows the problems of the server and keeps the form", async ({ page }) => {
  await setupFakeApi(page);
  // The upload carries ?language=, so the route matches the path, not the whole URL.
  await page.route((url) => url.pathname === "/catalogs", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: 422,
          headers: { "access-control-allow-origin": "*" },
          contentType: "application/json",
          body: JSON.stringify({
            detail: "The catalog was rejected.",
            errors: [{ row: 2, field: "title", message: "Too long" }],
          }),
        })
      : route.fallback(),
  );
  await signIn(page, "/catalog");
  await page.getByRole("button", { name: "Load example album" }).click();
  await page.getByRole("button", { name: "Check album" }).click();
  await expect(page.getByTestId("catalog-problem")).toContainText("Row 2 · title: Too long");
  await expect(page.getByTestId("album-track")).toHaveCount(3);
  await expect(page.getByRole("button", { name: "Check album" })).toBeEnabled();
});

test("the CSV upload is folded away under Advanced", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await expect(page.getByTestId("album-form")).toBeVisible();
  await expect(page.getByTestId("catalog-upload")).toBeHidden();
  await openCsvUpload(page);
  await expect(page.locator("#catalog-file")).toBeVisible();
});
