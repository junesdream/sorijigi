import { defineConfig } from "@playwright/test";

// End-to-end tests of the browser behaviour (drafts, navigation). They use a fake API
// (e2e/fake-api.ts), so only the Next dev server is needed: no backend, no LLM, no cost.
// `npm run test:e2e` (the first time: `npx playwright install chromium`).
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000, // the dev server compiles a page the first time it is visited
  fullyParallel: true,
  // One worker: the dev server compiles pages on demand and every worker is a browser. With two
  // workers on a small machine (swapping) the run got ten times slower and clicks timed out.
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://localhost:3000" },
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3000",
    reuseExistingServer: true,
    timeout: 120_000,
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } } },
    { name: "mobile-390", use: { viewport: { width: 390, height: 844 } } },
  ],
});
