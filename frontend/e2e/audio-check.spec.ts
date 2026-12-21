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

// The stages are folded under the summary line; open them to read one.
async function openDetails(page: Page) {
  await page.getByTestId("audio-details").locator("summary").click();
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

  // One line on top names the strongest hint; the stages are folded away until asked for
  const summary = card.getByTestId("audio-summary");
  await expect(summary).toHaveText(
    "Strong match: “Drunk” (Chamomile) in “Matching passages”. Listen and compare before " +
      "release. The AI-music detector flags this track (only you see this).",
  );
  await expect(summary).toHaveAttribute("data-band", "high");
  await expect(page.getByTestId("audio-stage-B")).toBeHidden();
  await openDetails(page);
  await expect(page.getByTestId("audio-stage-B")).toBeVisible();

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

  // F: the detector's answer with what it got wrong in our test, only for the owner
  const f = page.getByTestId("audio-stage-F");
  await expect(f.getByTestId("audio-detector-answer")).toHaveText(
    "The detector flags typical Suno or Udio artefacts in this track.",
  );
  await expect(f.getByTestId("audio-detector-rates")).toContainText(
    "flagged 2 of 688 human tracks (0.3 %; at most 0.9 % with 95 % confidence)",
  );
  await expect(f.getByTestId("audio-detector-rates")).toContainText("3 of 97 Suno tracks");
  await expect(f.getByTestId("audio-detector-rates")).toContainText("It misses most Suno tracks");
  await expect(f.getByTestId("audio-detector-window")).toContainText("Score 0.91 (flagged from 0.80)");
  await expect(f.getByTestId("audio-detector-window")).toContainText("0:00–2:00 of 3:20 only");
  await expect(f.getByTestId("audio-owner-only")).toBeVisible();
  await expect(f.getByTestId("audio-band")).toHaveCount(0); // a flag and error rates, no band

  // hints, not verdicts
  await expect(page.getByTestId("audio-note")).toContainText("does not show that a track is original");
  await expect(card.getByText("not legal advice")).toHaveCount(1); // said once, not per stage
  const link = rows.first().getByRole("link", { name: "Drunk" });
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", /noopener/);
});

test("a detector that does not flag says that this is no sign of a human-made track", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { notFlagged: true } });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);

  const f = page.getByTestId("audio-stage-F");
  await expect(f.getByTestId("audio-detector-answer")).toHaveText(
    "The detector does not flag typical Suno or Udio artefacts in this track.",
  );
  await expect(f.getByTestId("audio-detector-rates")).toContainText(
    "“not flagged” is no sign that the track was made by a person",
  );
  await expect(f.getByTestId("audio-detector-rates")).not.toContainText("a flag can be wrong too");
});

test("with the detector off on the server the card has no detector section", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { noDetector: true } });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);

  await openDetails(page);
  await expect(page.getByTestId("audio-stage-B")).toBeVisible();
  await expect(page.getByTestId("audio-stage-F")).toHaveCount(0);
  await expect(page.getByTestId("audio-detector")).toHaveCount(0);
  await expect(page.getByText("AI-music detector")).toHaveCount(0);
});

test("stage C shows what the vocals and the instrumental alone match", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { stems: true } });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);

  const c = page.getByTestId("audio-stage-C");
  await expect(c).toContainText("Vocals and instrumental");
  await expect(c.getByTestId("audio-stem-vocals")).toContainText(
    "No passage matched the references.",
  );
  const instrumental = c.getByTestId("audio-stem-instrumental");
  await expect(instrumental).toContainText("Hidden Beat");
  await expect(instrumental.getByTestId("audio-range")).toContainText("0:20–0:50");
  await expect(c.getByTestId("audio-stems-note")).toContainText("first 2:00 were split");
  await expect(c.getByTestId("audio-stems-note")).toContainText("Check by ear");
});

test("stage D shows the reference whose chords the track follows, with its limits", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { cover: true } });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);

  await openDetails(page);
  const d = page.getByTestId("audio-stage-D");
  await expect(d).toContainText("Cover and harmony");
  const row = d.getByTestId("audio-hint-row");
  await expect(row.getByRole("link", { name: "Old Tune" })).toHaveAttribute(
    "href", "https://example.org/o",
  );
  await expect(row).toContainText("Cover Band · CC-BY 4.0");
  await expect(row.getByTestId("audio-band")).toHaveText("medium · 7.2");
  await expect(row.getByTestId("audio-band")).toHaveAttribute(
    "aria-label", "medium, harmony score 7.2",
  );
  await expect(row).toContainText("Similar chord progression – it could be a cover");
  await expect(row.getByTestId("audio-cover-melody")).toHaveCount(0); // the melody did not run
  await expect(d.getByTestId("audio-cover-limits")).toContainText("Tested only on computer-made covers");
  await expect(d.getByTestId("audio-source")).toContainText("496 tracks · essentia");
  const order = await page.locator("[data-testid^='audio-stage-']").evaluateAll(
    (nodes) => nodes.map((n) => n.getAttribute("data-testid")),
  );
  expect(order.filter((id) => /^audio-stage-[A-G]$/.test(id ?? ""))).toEqual(
    ["audio-stage-A", "audio-stage-B", "audio-stage-F", "audio-stage-G", "audio-stage-D"],
  );
});

test("stage D names the melody when it ran, and says plainly when it found nothing", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { coverMelody: true } });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);
  await expect(page.getByTestId("audio-stage-D").getByTestId("audio-cover-melody")).toHaveText(
    "The melody line also lines up (melody score 3.4).",
  );

  const other = await page.context().newPage();
  await setupFakeApi(other, undefined, undefined, { audioCheck: { coverNothing: true } });
  await startRun(other);
  await uploadAudio(other);
  await expect(other.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);
  const d = other.getByTestId("audio-stage-D");
  await expect(d.getByTestId("audio-nothing")).toHaveText(
    "No reference has the same chords.",
  );
  await expect(d.getByTestId("audio-hint-row")).toHaveCount(0);
});

test("without stage D on the server the card has no such section", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: {} });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);
  await expect(page.getByTestId("audio-stage-D")).toHaveCount(0);
  await expect(page.getByText("Cover and harmony")).toHaveCount(0);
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

test("weak hints only are counted as likely chance, and no hint at all is said plainly", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { found: "weak", notFlagged: true } });
  await startRun(page);
  await uploadAudio(page);
  const summary = page.getByTestId("audio-summary");
  await expect(summary).toHaveText(
    "No clear match: 2 weak hints in 2 checks, likely chance.", SLOW,
  );
  await expect(summary).toHaveAttribute("data-kind", "weak");

  const other = await page.context().newPage();
  await setupFakeApi(other, undefined, undefined, { audioCheck: { found: "nothing", notFlagged: true } });
  await startRun(other);
  await uploadAudio(other);
  await expect(other.getByTestId("audio-summary")).toHaveText("No match in 2 checks.", SLOW);
});

test("a recording named by the recognition service shows with its excerpt and no strength", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, {
    audioCheck: { recognized: true, found: "weak", notFlagged: true },
  });
  await startRun(page);
  await uploadAudio(page);
  const summary = page.getByTestId("audio-summary");
  await expect(summary).toHaveText(
    "The recognition service names \u201cWarriors\u201d (Imagine Dragons). Not measured here: " +
      "listen and compare before release.", SLOW,
  );
  await expect(summary).toHaveAttribute("data-kind", "recognized");
  await openDetails(page);

  const a2 = page.getByTestId("audio-stage-A2");
  await expect(a2).toContainText("Recognition service");
  await expect(a2.getByRole("link", { name: "Warriors" })).toHaveAttribute(
    "href", "https://lis.tn/Warriors",
  );
  await expect(a2).toContainText("Imagine Dragons · Smoke + Mirrors · 2014");
  await expect(a2.getByTestId("audio-recognized-excerpt")).toHaveText(
    "Excerpt 0:40\u20130:52 of your track, at 00:40 in the recording",
  );
  await expect(a2.getByTestId("audio-band")).toHaveCount(0);
  await expect(a2).toContainText("no score, not measured here");
});

test("the large style set lists the nearest references without a strength", async ({ page }) => {
  await setupFakeApi(page, undefined, undefined, { audioCheck: { styleNearest: true } });
  await startRun(page);
  await uploadAudio(page);
  await expect(page.getByTestId("audio-check")).toHaveAttribute("data-status", "done", SLOW);
  await openDetails(page);

  const g = page.getByTestId("audio-stage-G");
  await expect(g.getByTestId("audio-style-nearest")).toHaveText(
    "The references nearest in sound, out of 496. With this many references a shared style " +
      "scores like a copy, so no strength is shown.",
  );
  await expect(g.getByRole("link", { name: "Calm Waters" })).toBeVisible();
  await expect(g.getByTestId("audio-band")).toHaveCount(0);
  await expect(g).not.toContainText("Some resemblance"); // no per-row strength sentence
  // The headline comes from the banded stages only (B's high hint)
  await expect(page.getByTestId("audio-summary")).toHaveAttribute("data-band", "high");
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
