import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const outDir = path.join(rootDir, "artifacts", "demo-clips");
const tempVideoDir = path.join(outDir, "_tmp");
const baseUrl = process.env.BASE_URL || "http://127.0.0.1:4173";

async function waitForServer(url, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // Retry until ready
    }
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error(`Timed out waiting for harness at ${url}`);
}

async function saveSegmentVideo(page, context, targetName) {
  const video = page.video();
  await context.close();
  if (!video) throw new Error(`Missing Playwright video recording for ${targetName}`);
  const srcPath = await video.path();
  const destPath = path.join(outDir, targetName);
  fs.mkdirSync(outDir, { recursive: true });
  fs.copyFileSync(srcPath, destPath);
  const size = fs.statSync(destPath).size;
  return { file: targetName, path: destPath, bytes: size };
}

async function main() {
  fs.rmSync(tempVideoDir, { recursive: true, force: true });
  fs.mkdirSync(tempVideoDir, { recursive: true });

  let serverProc = null;
  if (!process.env.BASE_URL) {
    const viteBin = path.join(rootDir, "node_modules", ".bin", process.platform === "win32" ? "vite.cmd" : "vite");
    serverProc = spawn(viteBin, ["--config", "vite.config.ts", "--port", "4173", "--strictPort"], {
      cwd: rootDir,
      shell: process.platform === "win32",
      stdio: "ignore",
    });
    await waitForServer(`${baseUrl}/driver`);
  }

  const hasBundledChromium = fs.existsSync(chromium.executablePath());
  const resolvedChannel =
    process.env.PLAYWRIGHT_CHANNEL ||
    (process.platform === "win32" && !hasBundledChromium ? "msedge" : undefined);

  const browser = await chromium.launch({ headless: true, channel: resolvedChannel });
  const recorded = [];

  try {
    // Segment 01: Guest priority ready + G1 +45m fog delay shown on Coordinator & ArrivalHealth
    {
      const context = await browser.newContext({
        viewport: { width: 1280, height: 800 },
        recordVideo: { dir: tempVideoDir, size: { width: 1280, height: 800 } },
      });
      const coord = await context.newPage();
      await coord.goto(`${baseUrl}/`);
      await coord.getByTestId("coord-reset").click();
      await coord.waitForTimeout(450);

      const guest = await context.newPage();
      await guest.goto(`${baseUrl}/guest?token=gst-g1`);
      await guest.getByRole("button", { name: "Confirm readiness" }).click();
      await guest.waitForTimeout(450);

      await coord.bringToFront();
      await coord.getByTestId("coord-apply-delay").click();
      await coord.waitForTimeout(800);

      recorded.push(await saveSegmentVideo(coord, context, "01-guest-ready-and-fog-delay.webm"));
    }

    // Segment 02: Warm Wait indoor wait -> driver confirms arrival -> approach instructions unlock + EN/HI toggle
    {
      const context = await browser.newContext({
        viewport: { width: 390, height: 844 },
        recordVideo: { dir: tempVideoDir, size: { width: 390, height: 844 } },
      });
      const guest = await context.newPage();
      await guest.goto(`${baseUrl}/guest?token=gst-g1`);
      await guest.evaluate(() => {
        window.localStorage.clear();
        window.__baraatMock?.resetMockState();
      });
      await guest.reload();
      await guest.waitForTimeout(500);

      const driver = await context.newPage();
      await driver.goto(`${baseUrl}/driver`);
      await driver.getByRole("button", { name: "Start journey" }).click();
      await driver.waitForTimeout(300);
      await driver.getByRole("button", { name: "Arrived" }).click();
      await driver.waitForTimeout(300);

      await guest.bringToFront();
      await guest.getByRole("status").filter({ hasText: "Proceed to pickup point" }).waitFor({ timeout: 8000 });
      await guest.waitForTimeout(600);
      await guest.getByRole("button", { name: "Switch to Hindi" }).click();
      await guest.waitForTimeout(700);

      recorded.push(await saveSegmentVideo(guest, context, "02-warm-wait-before-after-arrival.webm"));
    }

    // Segment 03: Pooled pickup boarded/completed state with MOCK/SIMULATED badge visible
    {
      const context = await browser.newContext({
        viewport: { width: 390, height: 844 },
        recordVideo: { dir: tempVideoDir, size: { width: 390, height: 844 } },
      });
      const driver = await context.newPage();
      await driver.goto(`${baseUrl}/driver?scenario=pooled_partial_no_show`);
      await driver.waitForTimeout(450);

      await driver.getByRole("button", { name: "Boarded" }).first().click();
      await driver.waitForTimeout(400);
      await driver.getByRole("button", { name: "Boarded" }).first().click();
      await driver.waitForTimeout(500);
      await driver.getByRole("button", { name: "Complete journey" }).click();
      await driver.getByText("Journey completed").waitFor({ timeout: 5000 });
      await driver.waitForTimeout(700);

      recorded.push(await saveSegmentVideo(driver, context, "03-final-pickup-completed.webm"));
    }
  } finally {
    await browser.close();
    fs.rmSync(tempVideoDir, { recursive: true, force: true });
    if (serverProc && !serverProc.killed) {
      serverProc.kill("SIGTERM");
    }
  }

  console.log(JSON.stringify({ baseUrl, clips: recorded }, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
