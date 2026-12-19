import { expect, test, type Page } from "@playwright/test";

interface MockBridge {
  resetMockState: () => void;
  simulatePlannerReassign: (
    runId: string,
    newMeetingPoint: string
  ) => { ok: boolean; code?: string; revision: number };
}

async function resetMockOrigin(page: Page): Promise<void> {
  await page.goto("/driver");
  await page.evaluate(() => {
    window.localStorage.clear();
    const bridge = (window as unknown as { __baraatMock?: MockBridge }).__baraatMock;
    bridge?.resetMockState();
  });
  await page.reload();
}

test.describe("R5 Simultaneous Actions & Write-Order Races", () => {
  test("Write Order 1: Driver starts journey first -> Roster locks & rejects planner reassignment", async ({
    context,
  }) => {
    const driverPage = await context.newPage();
    await resetMockOrigin(driverPage);

    await expect(driverPage.getByRole("button", { name: "Start journey" })).toBeVisible();
    await driverPage.getByRole("button", { name: "Start journey" }).click();
    await expect(driverPage.getByText("Roster Locked")).toBeVisible();
    await expect(driverPage.getByRole("button", { name: "Arrived" })).toBeVisible();

    const reassignResult = await driverPage.evaluate(() => {
      const bridge = (window as unknown as { __baraatMock: MockBridge }).__baraatMock;
      return bridge.simulatePlannerReassign("R1", "Gate 4");
    });
    expect(reassignResult.ok).toBe(false);
    expect(reassignResult.code).toBe("ONBOARD_PASSENGERS_PROTECTED");

    const guestPage = await context.newPage();
    await guestPage.goto("/guest?token=gst-g1");
    await expect(guestPage.getByRole("heading", { name: "Sharma Family" })).toBeVisible();
    await expect(
      guestPage
        .getByText(
          "Please remain inside the warm waiting area for now. We will notify you once your driver reaches the gate."
        )
        .first()
    ).toBeVisible();
    await expect(guestPage.locator("body")).not.toContainText("Gate 4");
    await expect(guestPage.locator("body")).not.toContainText(
      "Proceed to pickup point — your vehicle has arrived."
    );
  });

  test("Write Order 2: Planner bumps revision first -> Driver gets 409 diff & must review before acting", async ({
    page,
  }) => {
    await resetMockOrigin(page);
    await expect(page.getByText(/rev 1\b/i)).toBeVisible();
    await expect(page.getByRole("button", { name: "Start journey" })).toBeEnabled();

    const plannerResult = await page.evaluate(() => {
      const bridge = (window as unknown as { __baraatMock: MockBridge }).__baraatMock;
      return bridge.simulatePlannerReassign("R1", "Gate 4");
    });
    expect(plannerResult.ok).toBe(true);
    expect(plannerResult.revision).toBe(2);

    // Driver taps primary action holding stale rev 1 / ver 1
    await page.getByRole("button", { name: "Start journey" }).click();

    const alert = page.getByRole("alert");
    await expect(alert).toBeVisible();
    await expect(alert).toContainText("Authoritative revision: 2");
    await expect(alert).toContainText("Gate 4");

    // Zero silent state progression while stale conflict is unacknowledged
    await expect(page.getByRole("button", { name: "Start journey" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Arrived" })).toHaveCount(0);

    // Driver explicitly acknowledges diff, then performs a fresh action
    await page.getByRole("button", { name: "Review complete" }).click();
    await expect(page.getByRole("alert")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Start journey" })).toBeEnabled();

    await page.getByRole("button", { name: "Start journey" }).click();
    await expect(page.getByRole("button", { name: "Arrived" })).toBeVisible();
  });

  test("Simultaneous Driver + Guest tabs: Readiness & Driver ARRIVED unlock Warm Wait gate with 1 inbox update", async ({
    context,
  }) => {
    const driverPage = await context.newPage();
    await resetMockOrigin(driverPage);

    const guestPage = await context.newPage();
    await guestPage.goto("/guest?token=gst-g1");
    await expect(guestPage.getByRole("heading", { name: "Sharma Family" })).toBeVisible();
    await expect(guestPage.locator("body")).not.toContainText(
      "Proceed to pickup point — your vehicle has arrived."
    );

    // Guest confirms readiness (rev 1 -> rev 2)
    await guestPage.getByRole("button", { name: "Confirm readiness" }).click();
    await expect(guestPage.getByRole("button", { name: /Readiness confirmed/ })).toBeVisible();

    // Driver tab polls shared storage and syncs to rev 2 before acting
    await expect(driverPage.getByText(/rev 2\b/i)).toBeVisible({ timeout: 8000 });
    await driverPage.getByRole("button", { name: "Start journey" }).click();
    await expect(driverPage.getByRole("button", { name: "Arrived" })).toBeVisible();

    await driverPage.getByRole("button", { name: "Arrived" }).click();
    await expect(driverPage.getByText("ARRIVED")).toBeVisible();

    // Guest tab sees approach instruction via live polling without manual reload
    const approachBanner = guestPage.getByRole("status").filter({
      hasText: "Proceed to pickup point — your vehicle has arrived.",
    });
    await expect(approachBanner).toBeVisible({ timeout: 8000 });
    await expect(approachBanner).toContainText("Gate 2");
    await expect(approachBanner).toContainText("DL-01-BD-0101");

    // Private Inbox deduplicates to exactly 1 arrival update
    const inboxArrivalItems = guestPage.locator("section ul li", {
      hasText: "Proceed to pickup point — your vehicle has arrived.",
    });
    await expect(inboxArrivalItems).toHaveCount(1);
  });
});
