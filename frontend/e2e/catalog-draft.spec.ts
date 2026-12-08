import { expect, test } from "@playwright/test";

import { setupFakeApi } from "./fake-api";
import { menu, openCsvUpload, signIn, visitOtherPages } from "./helpers";

const CSV = {
  name: "tracks.csv",
  mimeType: "text/csv",
  buffer: Buffer.from(
    "title,artist,ai_tool,plan_at_generation,official_download,distributor,ai_parts," +
      "human_parts,target_platforms,monetize,notes\n" +
      "Draft Song,Test Artist,suno,pro,true,none,composition,lyrics,spotify,true,x\n",
  ),
};

async function createCatalog(page: import("@playwright/test").Page) {
  await signIn(page, "/catalog");
  await openCsvUpload(page);
  await page.locator("#catalog-file").setInputFiles(CSV);
  await page.getByRole("button", { name: "Create catalog" }).click();
  await expect(page.getByTestId("catalog-table")).toBeVisible();
}

test("the catalog is still there after visiting other pages and using the Catalog link", async ({ page }) => {
  const api = await setupFakeApi(page);
  await createCatalog(page);
  await visitOtherPages(page);
  await menu(page, "Catalog");
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  await expect(page.getByTestId("album-form")).toHaveCount(0);
  expect(api.catalogsCreated()).toBe(1);
});

test("/catalog without an id shows the catalog of this tab, also after a reload", async ({ page }) => {
  await setupFakeApi(page);
  await createCatalog(page);
  await page.goto("/catalog");
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  await expect(page).toHaveURL(/\/catalog\?id=cat1$/);
});

test("the Catalog link after a full page load puts the id back into the URL", async ({ page }) => {
  await setupFakeApi(page);
  await createCatalog(page);
  await page.goto("/"); // a full load: no page is kept in memory
  await menu(page, "Catalog");
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  await expect(page).toHaveURL(/\/catalog\?id=cat1$/);
  await page.goBack(); // replace, not push: back leaves the catalog page
  await expect(page).toHaveURL(/\/$/);
});

test("New catalog leaves the old catalog behind", async ({ page }) => {
  await setupFakeApi(page);
  await createCatalog(page);
  await page.getByRole("button", { name: "New catalog" }).click();
  await expect(page.getByTestId("album-form")).toBeVisible();
  await page.goto("/catalog");
  await expect(page.getByTestId("album-form")).toBeVisible();
});

test("a picked CSV is kept as a draft until the catalog is created", async ({ page }) => {
  const api = await setupFakeApi(page);
  await signIn(page, "/catalog");
  await openCsvUpload(page);
  await page.locator("#catalog-file").setInputFiles(CSV);
  await expect(page.getByTestId("catalog-selected")).toContainText("tracks.csv");
  await page.reload();
  // the fold is open again because a CSV was picked
  await expect(page.getByTestId("catalog-selected")).toContainText("tracks.csv");
  await page.getByRole("button", { name: "Create catalog" }).click(); // sends the restored file
  await expect(page.getByTestId("catalog-table")).toBeVisible();
  expect(api.catalogsCreated()).toBe(1);
  await page.getByRole("button", { name: "New catalog" }).click();
  await expect(page.getByTestId("catalog-selected")).toHaveCount(0); // the draft was cleared
});

test("Remove drops the picked CSV and its draft", async ({ page }) => {
  await setupFakeApi(page);
  await signIn(page, "/catalog");
  await openCsvUpload(page);
  await page.locator("#catalog-file").setInputFiles(CSV);
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await page.reload();
  await expect(page.getByTestId("catalog-selected")).toHaveCount(0);
});
