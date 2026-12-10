// Copy into the run folder (runs/pr-<n>/) next to plan.json and cases/.
// Every case is recorded, pass or fail: video, a screenshot at the end and a trace.
import { defineConfig, devices } from "@playwright/test";

const projects = (process.env.PLATFORMS ?? "chromium,firefox,mobile-chrome").split(",");
const all = {
  chromium: devices["Desktop Chrome"],
  firefox: devices["Desktop Firefox"],
  webkit: devices["Desktop Safari"],
  "mobile-chrome": devices["Pixel 7"],
  "mobile-safari": devices["iPhone 14"],
};

export default defineConfig({
  testDir: "cases",
  outputDir: "results/evidence",
  // No retries: a case that only passes on a second try is reported as flaky, never as passed.
  retries: 0,
  workers: 2,
  timeout: 60_000,
  reporter: [["json", { outputFile: "results/playwright.json" }], ["list"]],
  use: {
    baseURL: process.env.APP_URL,
    video: "on",
    screenshot: "on",
    trace: "on",
  },
  projects: projects.map((name) => ({ name, use: { ...all[name as keyof typeof all] } })),
});
