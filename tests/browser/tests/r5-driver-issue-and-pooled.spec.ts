import { expect, test } from "@playwright/test";

interface MockDriverBridge {
  simulateCoordinatorAckAndHandoff: (
    runId?: string,
    targetRunId?: string,
    targetCabId?: string,
    note?: string
  ) => unknown;
}

test.describe("R5 Driver Issues, Coordinator Handoff & Pooled Boarding (T09)", () => {
  test("Pooled run blocks PICK_UP / COMPLETE until every group is boarded or marked no-show", async ({
    page,
  }) => {
    await page.goto("/driver?scenario=pooled_partial_no_show");
    await expect(page.getByText("Sharma")).toBeVisible();
    await expect(page.getByText("Mehta")).toBeVisible();
    await expect(
      page.getByText("Confirm boarding or no-show for every family before completing the trip.")
    ).toBeVisible();

    const boardNextBtn = page.getByRole("button", { name: "Board next group" });
    await expect(boardNextBtn).toBeDisabled();

    // Board Sharma (first family), leave Mehta unresolved -> primary transition still blocked
    await page.getByRole("button", { name: "Boarded" }).first().click();
    await expect(page.getByText("✓ Boarded")).toBeVisible();
    await expect(boardNextBtn).toBeDisabled();

    // Mark Mehta no-show -> run advances to PICKED_UP and requires coordinator ack before closing
    await page.getByRole("button", { name: "Mark no-show" }).first().click();
    await expect(page.getByText("PICKED_UP")).toBeVisible();
    await expect(page.getByText("No-show")).toBeVisible();

    const completeBtn = page.getByRole("button", { name: "Complete journey" });
    await expect(completeBtn).toBeDisabled();

    // Coordinator acknowledges no-show exception -> completion unlocks cleanly
    await page.evaluate(() => {
      const bridge = (window as unknown as { __baraatMock: MockDriverBridge }).__baraatMock;
      bridge.simulateCoordinatorAckAndHandoff(
        "R1",
        "R1",
        "Cab 01",
        "No-show logged; proceed with onboard Sharma family."
      );
    });
    await expect(completeBtn).toBeEnabled({ timeout: 8000 });

    await completeBtn.click();
    await expect(page.getByText("Journey completed")).toBeVisible();
  });

  test("Active-journey REPORT_ISSUE protects onboard passengers until coordinator ack & handoff", async ({
    page,
  }) => {
    await page.goto("/driver?scenario=driver_issue_handoff");
    await expect(page.getByText("PICKED_UP")).toBeVisible();

    await page.getByRole("button", { name: "Report issue" }).click();
    await page.getByLabel("Issue category").selectOption("TRAFFIC_BLOCK");
    await page
      .getByPlaceholder(/Optional safe note/)
      .fill("Barricade blocking Gate 2 approach road.");
    await page.getByRole("button", { name: "Submit issue & handoff note" }).click();

    await expect(
      page.getByText("Waiting for coordinator acknowledgment — onboard passengers protected.")
    ).toBeVisible();
    await expect(
      page.getByText("Cannot complete journey while an active issue awaits coordinator acknowledgment.")
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Complete journey" })).toBeDisabled();

    // Coordinator acknowledges & records handoff -> completion unlocks safely
    await page.evaluate(() => {
      const bridge = (window as unknown as { __baraatMock: MockDriverBridge }).__baraatMock;
      bridge.simulateCoordinatorAckAndHandoff(
        "R1",
        "R2",
        "Cab 02",
        "Coordinator confirmed transfer to Cab 02."
      );
    });

    await expect(page.getByText("Handoff recorded by coordinator")).toBeVisible({ timeout: 8000 });
    await expect(page.getByText("Replacement cab: Cab 02")).toBeVisible();

    const completeBtn = page.getByRole("button", { name: "Complete journey" });
    await expect(completeBtn).toBeEnabled();
    await completeBtn.click();
    await expect(page.getByText("Journey completed")).toBeVisible();
  });

  test("Offline banner blocks mutations and Retry & Reconcile surfaces updated instructions", async ({
    page,
  }) => {
    await page.goto("/driver?scenario=normal");
    await expect(page.getByRole("button", { name: "Start journey" })).toBeEnabled();

    // Drop offline mid-session using the mock switcher
    await page.getByRole("button", { name: "offline_then_reconcile" }).click();

    await expect(
      page.getByText("Offline — showing last synced roster. Actions are disabled until connection is restored.")
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Start journey" })).toBeDisabled();

    await page.getByRole("button", { name: "Retry & Reconcile" }).click();
    await expect(
      page.getByText("Reconciled after reconnect — review updated instructions before tapping.")
    ).toBeVisible();
    await expect(page.getByRole("button", { name: "Start journey" })).toBeDisabled();

    await page.getByRole("button", { name: "Review complete" }).click();
    await expect(page.getByText("NDLS · Gate 4 (Reassigned) · 05:15 am IST")).toBeVisible();
    await expect(page.getByRole("button", { name: "Start journey" })).toBeEnabled();
  });
});
