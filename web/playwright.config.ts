import { defineConfig } from "@playwright/test";

const junitOut = process.env.AETHER_PLAYWRIGHT_JUNIT;

export default defineConfig({
  testDir: "./tests/e2e",
  workers: 1,
  timeout: 30_000,
  retries: 0,
  reporter: junitOut ? [["list"], ["junit", { outputFile: junitOut }]] : [["list"]],
  use: {
    baseURL: process.env.AETHER_BASE_URL ?? "http://127.0.0.1:8765",
    channel: "msedge",
    headless: true,
    viewport: { width: 1440, height: 900 },
  },
});
