import { defineConfig } from "@playwright/test";

// F3 backup recordings (PLAN §5 F3): `npx playwright test -c playwright.record.config.ts`.
// Each demo moment is recorded at 1920x1080 (<= 90 s) into docs/finale/videos/, plus one end-to-end run;
// full-screen captures of every screen go to docs/finale/fig/ for the deck's backup slides.
const PORT = 8011;

export default defineConfig({
  testDir: "./e2e",
  testMatch: /record\.spec\.ts/,
  timeout: 180_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    viewport: { width: 1920, height: 1080 },
    video: { mode: "on", size: { width: 1920, height: 1080 } },
  },
  webServer: {
    command: `python -m uvicorn api.main:app --port ${PORT}`,
    cwd: "..",
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
