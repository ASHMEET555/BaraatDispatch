import fs from "node:fs";
import { chromium, defineConfig } from "@playwright/test";

const baseURL = process.env.BASE_URL || "http://127.0.0.1:4173";
const hasBundledChromium = fs.existsSync(chromium.executablePath());
const resolvedChannel =
  process.env.PLAYWRIGHT_CHANNEL ||
  (process.platform === "win32" && !hasBundledChromium ? "msedge" : undefined);

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30000,
  reporter: [["list"]],
  use: {
    baseURL,
    headless: true,
    channel: resolvedChannel,
    trace: "retain-on-failure",
  },
  webServer: process.env.BASE_URL
    ? undefined
    : {
        command: "npm run harness",
        url: "http://127.0.0.1:4173/driver",
        reuseExistingServer: !process.env.CI,
        timeout: 30000,
      },
});
