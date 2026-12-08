import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { makeDraftReport } from "./report-fixture";
import { reviewCatalog } from "./review-catalog";
import { signIn } from "./helpers";

const BULK_COMMENT = "Bulk approved: all checks allowed";

// Three clean tracks and six that must stay for an individual review: a verdict with conditions,
// a license that blocks monetization, a failed check, a check with an error message that the
// table (verdicts only) cannot show (so the draft report has to be read), and two platforms whose
// monetization answer is "unclear" or "not_allowed" for a person who wants to earn money. The
// third clean track has the same "not_allowed" platform but does not want to earn money.
const TRACKS = [
  { run_id: "r1", title: "Clean One", report: makeDraftReport({}) },
  { run_id: "r2", title: "Clean Two", report: makeDraftReport({}) },
  {
    run_id: "r3", title: "No Money Wanted",
    report: makeDraftReport({ monetize: false, platformMonetization: { spotify: "not_allowed" } }),
  },
  { run_id: "r4", title: "With Conditions", report: makeDraftReport({ verdicts: { spotify: "allowed_with_conditions" } }) },
  { run_id: "r5", title: "License Blocked", report: makeDraftReport({ license: "not_allowed" }) },
  { run_id: "r6", title: "Failed Check", report: makeDraftReport({ verdicts: { spotify: "unclear" }, error: "spotify" }) },
  { run_id: "r7", title: "Hidden Error", report: makeDraftReport({ error: "youtube_channel" }) },
  { run_id: "r8", title: "Money Unclear", report: makeDraftReport({ platformMonetization: { spotify: "unclear" } }) },
  { run_id: "r9", title: "Money Not Allowed", report: makeDraftReport({ platformMonetization: { youtube_channel: "not_allowed" } }) },
];
const STAY = ["With Conditions", "License Blocked", "Failed Check", "Hidden Error", "Money Unclear", "Money Not Allowed"];

async function openCatalog(page: import("@playwright/test").Page, refuse: string[] = [], tracks = TRACKS) {
  const review = reviewCatalog(tracks, refuse);
  const api = await setupFakeApi(page, undefined, review);
  await signIn(page, "/catalog?id=cat1");
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  return api;
}

const rowOf = (page: import("@playwright/test").Page, title: string) =>
  page.getByTestId("catalog-row").filter({ hasText: title });

test("Approve all clean tracks asks first with the number, then approves only the clean ones", async ({ page }) => {
  const api = await openCatalog(page);
  await expect(page.getByTestId("catalog-counts")).toContainText("9 waiting for review");

  await page.getByTestId("bulk-approve-button").click();
  const confirm = page.getByTestId("bulk-confirm");
  await expect(confirm).toContainText("Approve 3 tracks?");
  await expect(page.getByTestId("bulk-titles").getByRole("listitem")).toHaveText(["Clean One", "Clean Two", "No Money Wanted"]);
  await expect(confirm).toContainText("The other 6 tracks waiting for review stay for individual review");
  await expect(confirm).toContainText(BULK_COMMENT);
  expect(api.reviews()).toHaveLength(0); // nothing is sent before the confirmation

  // Cancel: still nothing sent
  await confirm.getByRole("button", { name: "Cancel" }).click();
  await expect(confirm).toHaveCount(0);
  expect(api.reviews()).toHaveLength(0);

  await page.getByTestId("bulk-approve-button").click();
  await page.getByTestId("bulk-confirm-button").click();
  await expect(page.getByTestId("bulk-result")).toContainText("Approved 3 tracks.");

  // the existing review call, once per clean track: approve, no overrides, the bulk comment
  expect(api.reviews()).toEqual([
    { runId: "r1", body: { action: "approve", overrides: [], comment: BULK_COMMENT } },
    { runId: "r2", body: { action: "approve", overrides: [], comment: BULK_COMMENT } },
    { runId: "r3", body: { action: "approve", overrides: [], comment: BULK_COMMENT } },
  ]);

  // the others stay waiting, each with its own Review link; the approved ones are done
  for (const title of STAY) {
    await expect(rowOf(page, title).getByRole("link", { name: "Review" })).toBeVisible();
  }
  for (const title of ["Clean One", "Clean Two", "No Money Wanted"]) {
    await expect(rowOf(page, title).getByRole("link", { name: "Open" })).toBeVisible();
  }
  await expect(page.getByTestId("catalog-counts")).toContainText("6 waiting for review");
});

test("one other track: the sentence is in the singular", async ({ page }) => {
  await openCatalog(page, [], TRACKS.slice(0, 4));
  await page.getByTestId("bulk-approve-button").click();
  await expect(page.getByTestId("bulk-confirm")).toContainText(
    "The other 1 track waiting for review stays for individual review",
  );
});

test("a person who wants to earn money: a platform with monetization not_allowed or unclear blocks", async ({ page }) => {
  await openCatalog(page);
  await page.getByTestId("bulk-approve-button").click();
  const titles = page.getByTestId("bulk-titles");
  await expect(titles).toContainText("Clean One");
  await expect(titles).not.toContainText("Money Unclear");
  await expect(titles).not.toContainText("Money Not Allowed");
  // the same platform answer does not block a person who does not want to earn money
  await expect(titles).toContainText("No Money Wanted");
});

test("with no clean track the button explains it and sends nothing", async ({ page }) => {
  const api = await openCatalog(page, [], TRACKS.slice(3));
  await page.getByTestId("bulk-approve-button").click();
  await expect(page.getByTestId("bulk-none")).toContainText("No track qualifies");
  await expect(page.getByTestId("bulk-none")).toContainText("6 tracks waiting for review");
  await expect(page.getByTestId("bulk-confirm")).toHaveCount(0);
  expect(api.reviews()).toHaveLength(0);
});

test("a track that is not waiting any more is listed and the others are still approved", async ({ page }) => {
  const api = await openCatalog(page, ["r1"]);
  await page.getByTestId("bulk-approve-button").click();
  await page.getByTestId("bulk-confirm-button").click();
  const result = page.getByTestId("bulk-result");
  await expect(result).toContainText("Approved 2 tracks.");
  await expect(result).toContainText("Clean One: The run is not waiting for a review.");
  expect(api.reviews().map((review) => review.runId)).toEqual(["r2", "r3"]);
});

test("no button when no track waits for review", async ({ page }) => {
  await openCatalog(page, [], []);
  await expect(page.getByTestId("bulk-approve")).toHaveCount(0);
});
