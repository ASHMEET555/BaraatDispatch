import { expect, test } from "@playwright/test";

const isRemoteStaging = Boolean(process.env.BASE_URL);

test.describe("T16 Three-Session Sync (Coordinator + Driver + Guest)", () => {
  test("Coordinator, Driver, and Guest converge cleanly after +45m delay/reassignment and arrival", async ({
    browser,
    context,
  }) => {
    const driverPath = process.env.DRIVER_TOKEN
      ? `/driver?token=${encodeURIComponent(process.env.DRIVER_TOKEN)}`
      : "/driver";
    const guestPath = process.env.GUEST_TOKEN
      ? `/guest?token=${encodeURIComponent(process.env.GUEST_TOKEN)}`
      : "/guest?token=gst-g1";
    const coordPath = process.env.COORDINATOR_TOKEN
      ? `/?token=${encodeURIComponent(process.env.COORDINATOR_TOKEN)}`
      : "/";

    // On integrated staging URLs, open 3 separate contexts; on local harness, share context storage.
    const coordContext = isRemoteStaging ? await browser.newContext() : context;
    const driverContext = isRemoteStaging ? await browser.newContext() : context;
    const guestContext = isRemoteStaging ? await browser.newContext() : context;

    const coordPage = await coordContext.newPage();
    await coordPage.goto(coordPath);

    if (!isRemoteStaging) {
      await coordPage.getByTestId("coord-reset").click();
      await expect(coordPage.getByTestId("coord-revision")).toHaveText(/rev 1\b/i);
    }

    const driverPage = await driverContext.newPage();
    await driverPage.goto(driverPath);
    await expect(driverPage.getByRole("heading", { level: 1 })).toBeVisible();

    const guestPage = await guestContext.newPage();
    await guestPage.goto(guestPath);
    await expect(guestPage.getByRole("heading", { level: 1 })).toBeVisible();

    if (isRemoteStaging) {
      // On live staging URL, verify all three portals render authenticated scope without errors.
      await expect(coordPage.locator("body")).not.toContainText("Application error");
      await expect(driverPage.locator("body")).not.toContainText("Session expired");
      await expect(guestPage.locator("body")).not.toContainText("Session expired");
      await coordContext.close();
      await driverContext.close();
      await guestContext.close();
      return;
    }

    // 1. Coordinator applies +45m fog delay & reassignment (rev 1 -> rev 2, R1 shifted to Gate 4)
    await coordPage.getByTestId("coord-apply-delay").click();
    await expect(coordPage.getByTestId("coord-revision")).toHaveText(/rev 2\b/i);
    await expect(coordPage.getByText(/DELAYED \+45m \(Fog\)/)).toBeVisible();
    await expect(coordPage.getByTestId("coord-group-G1")).toContainText("Gate 4");
    await expect(coordPage.getByTestId("coord-group-G2")).toContainText("R2");

    // 2. Driver tab converges to rev 2 & Gate 4, then drives through EN_ROUTE (rev 3) -> ARRIVED (rev 4)
    await expect(driverPage.getByText(/rev 2\b/i)).toBeVisible({ timeout: 8000 });
    await expect(driverPage.getByText(/Gate 4/).first()).toBeVisible();
    await driverPage.getByRole("button", { name: "Start journey" }).click();
    await expect(driverPage.getByRole("button", { name: "Arrived" })).toBeVisible();
    await driverPage.getByRole("button", { name: "Arrived" }).click();
    await expect(driverPage.getByText("ARRIVED")).toBeVisible();
    await expect(driverPage.getByText(/rev 4\b/i)).toBeVisible();

    // 3. Coordinator and Guest tabs both converge onto committed rev 4 + Gate 4 arrival
    await expect(coordPage.getByTestId("coord-revision")).toHaveText(/rev 4\b/i, {
      timeout: 8000,
    });
    await expect(coordPage.getByTestId("coord-run-R1")).toContainText("ARRIVED");
    await expect(coordPage.getByTestId("coord-group-G1")).toContainText("VEHICLE_AT_MEETING_POINT");

    const approachBanner = guestPage.getByRole("status").filter({
      hasText: "Proceed to pickup point — your vehicle has arrived.",
    });
    await expect(approachBanner).toBeVisible({ timeout: 8000 });
    await expect(approachBanner).toContainText("Gate 4");
    await expect(guestPage.getByText(/rev 4\b/i).first()).toBeVisible();

    const inboxArrivalItems = guestPage.locator("section ul li", {
      hasText: "Proceed to pickup point — your vehicle has arrived.",
    });
    await expect(inboxArrivalItems).toHaveCount(1);
  });
});
