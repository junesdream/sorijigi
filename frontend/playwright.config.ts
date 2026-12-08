import { defineConfig } from "@playwright/test";

// End-to-end tests of the browser behaviour (drafts, navigation). They use a fake API
// (e2e/fake-api.ts), so no backend, no LLM and no cost. The app under test is the production
// build (`npm run build && npm run start`, built and started by Playwright): the dev server
// compiles every page on first visit and, on a small machine under load, took more than 30 s for
// a navigation. `npm run test:e2e` (the first time: `npx playwright install chromium`).
// A server that already runs on the port is not reused (it could be a dev server): stop it, or
// pick another port with E2E_PORT.
const PORT = process.env.E2E_PORT ?? "3000";
const URL = `http://localhost:${PORT}`;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: true,
  // One worker: every worker is a browser, and on a small machine (swapping) two workers made a
  // run ten times slower and clicks timed out.
  workers: 1,
  reporter: "list",
  use: { baseURL: URL },
  webServer: {
    command: `npm run build && npm run start -- --port ${PORT}`,
    url: URL,
    reuseExistingServer: false,
    stdout: "pipe", // a failed build says why (type errors are on stdout)
    timeout: 600_000, // a build on a small machine
    // The fake API answers on this address (e2e/fake-api.ts), so the build must point there.
    env: { NEXT_PUBLIC_API_URL: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000" },
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 900 } } },
    { name: "mobile-390", use: { viewport: { width: 390, height: 844 } } },
  ],
});
