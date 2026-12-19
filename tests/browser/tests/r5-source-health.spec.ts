import { expect, test } from "@playwright/test";

test.describe("R5 Independent Source Health & Manual Override Widget (T06 UI)", () => {
  test("Renders RailRadar (Train) and Aviationstack (Flight) cards independently without invalid dates", async ({
    page,
  }) => {
    await page.goto("/health?scenario=normal");

    await expect(page.getByText("Train Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Flight Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("railradar")).toBeVisible();
    await expect(page.getByText("aviationstack")).toBeVisible();
    await expect(page.getByText("SIMULATED / MOCK")).toHaveCount(2);
    await expect(page.getByText(/Heuristic window:/)).toHaveCount(2);

    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("Invalid Date");
    expect(bodyText).not.toContain("NaN");
  });

  test("Flight Rate Limited state leaves healthy Train card visible", async ({ page }) => {
    await page.goto("/health?scenario=offline");

    await expect(page.getByText("Train Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("12301 · Rajdhani (Mehta)")).toBeVisible();
    await expect(page.getByText("Degraded", { exact: true })).toBeVisible();

    await expect(page.getByText("Flight Feed", { exact: true })).toBeVisible();
    await expect(page.getByText("Rate Limited", { exact: true })).toBeVisible();
    await expect(page.getByText("Flight feed rate-limited; train feed remains active.")).toBeVisible();
  });

  test("Manual override expiry renders cleanly without Invalid Date", async ({ page }) => {
    await page.goto("/health?scenario=manual_override");

    await expect(page.getByText(/Manual override active:/)).toBeVisible();
    await expect(page.getByText(/Station master confirmed platform 4/)).toBeVisible();
    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("Invalid Date");
    expect(bodyText).not.toContain("NaN");
  });
});
