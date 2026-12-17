import { defineConfig } from "@playwright/test";

// Smoke test of the finale demo (PLAN §5 E acceptance): the FastAPI app serves the built
// dashboard (web/dist) and the artifacts, offline, exactly as `make demo` does.
const PORT = 8010;

export default defineConfig({
  testDir: "./e2e",
  testIgnore: /record\.spec\.ts/,
  timeout: 90_000,
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${PORT}`, viewport: { width: 1920, height: 1080 } },
  webServer: {
    command: `python -m uvicorn api.main:app --port ${PORT}`,
    cwd: "..",
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
