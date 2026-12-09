// Renders cover.html to cover.png (1600 x 900). Needs Playwright (frontend/node_modules) and a
// network connection once, for the Google fonts. Run from the repository root:
//   node docs/showcase/render-cover.mjs
import { createRequire } from "node:module";
import { statSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(resolve(here, "../../frontend/package.json"));
const { chromium } = require("playwright-core");

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1 });
await page.goto(pathToFileURL(resolve(here, "cover.html")).href);
await page.evaluate(() => document.fonts.ready);
await page.evaluate(() => Promise.all([
  document.fonts.load('176px "Dokdo"', "소리지기"),
  document.fonts.load('700 64px "Orbitron"'),
  document.fonts.load('500 30px "Geist"'),
]));
await page.screenshot({ path: resolve(here, "cover.png") });
await browser.close();
console.log("cover.png", (statSync(resolve(here, "cover.png")).size / 1e6).toFixed(2), "MB");
