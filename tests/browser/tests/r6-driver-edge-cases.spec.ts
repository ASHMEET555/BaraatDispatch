import { expect, test } from "@playwright/test";

test.describe("R6 Driver Wrong-Gate & Rapid Double-Tap Resilience (T09)", () => {
  test("Rapid double-tap on transition buttons executes only one state transition & rev +1", async ({
    page,
  }) => {
    await page.goto("/driver");
    await page.evaluate(() => {
      window.localStorage.clear();
      (window as unknown as { __baraatMock?: { resetMockState: () => void } }).__baraatMock?.resetMockState();
    });
    await page.reload();

    await expect(page.getByText(/rev 1\b/i)).toBeVisible();
    const startBtn = page.getByRole("button", { name: "Start journey" });
    await expect(startBtn).toBeEnabled();

    // Two synchronous DOM clicks within the same tick must be blocked by actionInFlightRef
    await page.evaluate(() => {
      const btn = Array.from(document.querySelectorAll("button")).find(
        (el) => el.textContent?.trim() === "Start journey"
      );
      btn?.click();
      btn?.click();
    });

    await expect(page.getByText("EN_ROUTE")).toBeVisible();
    await expect(page.getByText(/rev 2\b/i)).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);

    // Repeat rapid double-click on Arrived
    await page.evaluate(() => {
      const btn = Array.from(document.querySelectorAll("button")).find(
        (el) => el.textContent?.trim() === "Arrived"
      );
      btn?.click();
      btn?.click();
    });

    await expect(page.getByText("ARRIVED")).toBeVisible();
    await expect(page.getByText(/rev 3\b/i)).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
  });

  test("WRONG_GATE report revokes misleading guest approach instruction & holds for coordinator ack", async ({
    context,
  }) => {
    const driverPage = await context.newPage();
    await driverPage.goto("/driver");
    await driverPage.evaluate(() => {
      window.localStorage.clear();
      (window as unknown as { __baraatMock?: { resetMockState: () => void } }).__baraatMock?.resetMockState();
    });
    await driverPage.reload();

    await driverPage.getByRole("button", { name: "Start journey" }).click();
    await driverPage.getByRole("button", { name: "Arrived" }).click();
    await expect(driverPage.getByText("ARRIVED")).toBeVisible();

    const guestPage = await context.newPage();
    await guestPage.goto("/guest?token=gst-g1");
    await expect(
      guestPage.getByText("Proceed to pickup point — your vehicle has arrived.").first()
    ).toBeVisible();

    // Driver realizes wrong gate -> files WRONG_GATE issue
    await driverPage.getByRole("button", { name: "Report issue" }).click();
    await driverPage.getByLabel("Issue category").selectOption("WRONG_GATE");
    await driverPage
      .getByPlaceholder(/Optional safe note/)
      .fill("Reached Gate 1 instead of Gate 2.");
    await driverPage.getByRole("button", { name: "Submit issue & handoff note" }).click();

    await expect(
      driverPage.getByText("Waiting for coordinator acknowledgment — onboard passengers protected.")
    ).toBeVisible();

    // Guest Warm Wait polls update and immediately suppresses the misleading Gate 2 approach banner
    await expect(
      guestPage.getByRole("heading", { name: "Proceed to pickup point — your vehicle has arrived." })
    ).toHaveCount(0, { timeout: 8000 });
    await expect(
      guestPage
        .getByText(
          "Please remain inside the warm waiting area for now. We will notify you once your driver reaches the gate."
        )
        .first()
    ).toBeVisible({ timeout: 8000 });
  });
});
