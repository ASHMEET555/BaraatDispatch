import { expect, test } from "@playwright/test";

test.describe("R6 Provider Fault Matrix UI (T06 & T08)", () => {
  test("fault_auth_401: RailRadar 401 Auth Error keeps Flight feed Healthy & independent", async ({
    page,
  }) => {
    await page.goto("/health?scenario=fault_auth_401");

    await expect(page.getByText("Train Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Auth Error", { exact: true })).toBeVisible();
    await expect(page.getByText(/credentials invalid or expired \(401\)/)).toBeVisible();
    await expect(page.getByText("Manual correction recommended.")).toBeVisible();

    await expect(page.getByText("Flight Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Healthy", { exact: true })).toBeVisible();
    await expect(page.getByText(/Heuristic window:/)).toHaveCount(1);
    await expect(page.getByText("SIMULATED / MOCK")).toHaveCount(2);

    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("Invalid Date");
    expect(bodyText).not.toContain("NaN");
  });

  test("fault_rate_limit_429: Aviationstack 429 cooldown keeps Train feed Healthy & independent", async ({
    page,
  }) => {
    await page.goto("/health?scenario=fault_rate_limit_429");

    await expect(page.getByText("Flight Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Rate Limited", { exact: true })).toBeVisible();
    await expect(page.getByText("Cooldown: 120s")).toBeVisible();
    await expect(page.getByText(/Quota left: 0/)).toBeVisible();
    await expect(page.getByText("Manual correction recommended.")).toBeVisible();

    await expect(page.getByText("Train Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Healthy", { exact: true })).toBeVisible();
    await expect(page.getByText(/Heuristic window:/)).toHaveCount(1);
    await expect(page.getByText("SIMULATED / MOCK")).toHaveCount(2);
  });

  test("fault_5xx_circuit_open: Upstream 5xx trips Train Circuit Open without hiding Flight health", async ({
    page,
  }) => {
    await page.goto("/health?scenario=fault_5xx_circuit_open");

    await expect(page.getByText("Train Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Circuit Open", { exact: true })).toBeVisible();
    await expect(page.getByText("Cooldown: 90s")).toBeVisible();
    await expect(page.getByText("Manual correction recommended.")).toBeVisible();

    await expect(page.getByText("Flight Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Healthy", { exact: true })).toBeVisible();
    await expect(page.getByText("SIMULATED / MOCK")).toHaveCount(2);
  });

  test("fault_diversion_and_terminal_change: Feed conflict & manual override with zero phantom arrival", async ({
    page,
  }) => {
    await page.goto("/health?scenario=fault_diversion_and_terminal_change");

    await expect(page.getByText("Flight Feed", { exact: true })).toBeVisible();
    await expect(page.getByText(/DIVERTED · Terminal changed T3 -> T2/)).toBeVisible();
    await expect(
      page.getByText("Feed conflict detected — preserving last trusted update.")
    ).toBeVisible();
    await expect(page.getByText("Manual correction recommended.")).toBeVisible();
    await expect(page.getByText(/Manual override active:/)).toBeVisible();
    await expect(
      page.getByText(/Diversion confirmed; shifted to DEL Terminal 2 \(not arrived\)/)
    ).toBeVisible();

    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("ARRIVED");
    expect(bodyText).not.toContain("Invalid Date");
    expect(bodyText).not.toContain("NaN");
  });
});
