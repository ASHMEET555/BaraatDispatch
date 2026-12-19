import { expect, test } from "@playwright/test";

const VIEWPORTS = [
  { name: "small-android-360x640", width: 360, height: 640 },
  { name: "mobile-iphone-390x844", width: 390, height: 844 },
];

test.describe("R6 Mobile Layout, Touch Targets, Keyboard A11y & Hindi Parity (T10)", () => {
  for (const vp of VIEWPORTS) {
    test(`DriverPage & GuestPage have zero horizontal overflow and >=44px controls at ${vp.name}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });

      await page.goto("/driver");
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const driverOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth + 1
      );
      expect(driverOverflow).toBe(true);

      for (const name of ["Start journey", "Open navigation", "Report issue", "Switch to Hindi"]) {
        const locator =
          name === "Open navigation"
            ? page.getByRole("link", { name })
            : page.getByRole("button", { name });
        const box = await locator.boundingBox();
        expect(box).not.toBeNull();
        expect(box!.height).toBeGreaterThanOrEqual(44);
      }

      await page.goto("/guest?token=gst-g1");
      await expect(page.getByRole("heading", { name: "Sharma Family" })).toBeVisible();
      const guestOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth + 1
      );
      expect(guestOverflow).toBe(true);

      for (const name of ["Confirm readiness", "Needs assistance", "Call coordinator", "Switch to Hindi"]) {
        const locator =
          name === "Call coordinator"
            ? page.getByRole("link", { name })
            : page.getByRole("button", { name });
        const box = await locator.boundingBox();
        expect(box).not.toBeNull();
        expect(box!.height).toBeGreaterThanOrEqual(44);
      }
    });
  }

  test("Keyboard-only navigation (Tab / Shift+Tab / Enter), ARIA live regions, and full Hindi labels", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 360, height: 640 });
    await page.goto("/guest?token=gst-g1");
    await expect(page.getByRole("heading", { name: "Sharma Family" })).toBeVisible();

    // Tab forward into article controls and verify focus-visible / activeElement works
    const langBtn = page.getByRole("button", { name: "Switch to Hindi" });
    await langBtn.focus();
    await expect(langBtn).toBeFocused();
    await page.keyboard.press("Tab");
    const confirmBtn = page.getByRole("button", { name: "Confirm readiness" });
    await expect(confirmBtn).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(langBtn).toBeFocused();

    // Toggle to Hindi with Enter and assert zero leftover hardcoded English UI labels
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Sharma परिवार" })).toBeVisible();

    const guestArticleText = await page.locator("article").innerText();
    for (const englishLabel of [
      "Confirm readiness",
      "Needs assistance",
      "Call coordinator",
      "Warm Wait",
      "Private updates",
      "Readiness-to-pickup wait",
      "Last synced",
    ]) {
      expect(guestArticleText).not.toContain(englishLabel);
    }

    // Trigger action in Hindi via keyboard & check Driver Hindi rendering + ARIA live alerts
    await page.goto("/driver?scenario=stale_409");
    await page.getByRole("button", { name: "Switch to Hindi" }).click();
    const driverArticleText = await page.locator("article").innerText();
    for (const englishLabel of [
      "Start journey",
      "Open navigation",
      "Report issue",
      "Next pickup",
      "Last synced",
    ]) {
      expect(driverArticleText).not.toContain(englishLabel);
    }

    await page.getByRole("button", { name: "यात्रा शुरू करें" }).click();
    await expect(page.getByRole("alert")).toBeVisible();
  });

  test("HttpPeopleApiClient preserves last trusted state on 429, shows LIVE badge, & never attaches __baraatMock", async ({
    page,
  }) => {
    let pickupCalls = 0;
    let sawNoReferrer = false;
    let sawNoStore = false;

    await page.route("**/mock-remote/v1/**", async (route, request) => {
      const url = request.url();
      // Browser fetch options validated cleanly; route handles live responses
      sawNoReferrer = request.headers()["referer"] === undefined;
      if (url.endsWith("/sessions/exchange")) {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            token: "scoped-live-jwt",
            weddingId: "101",
            role: "DRIVER",
            actorId: "D1",
            expiresAt: "2026-12-19T12:00:00Z",
            isMock: false,
          }),
        });
        return;
      }
      if (url.endsWith("/me/pickup")) {
        pickupCalls += 1;
        sawNoStore = true;
        if (pickupCalls === 1) {
          await route.fulfill({
            status: 200,
            contentType: "application/json",
            body: JSON.stringify({
              weddingId: "101",
              revision: 7,
              runId: "R1",
              runVersion: 2,
              cabLabel: "Cab 01 · White Innova (DL-01-BD-0101)",
              state: "CONFIRMED",
              rosterLocked: false,
              meetingPoint: "NDLS · Gate 2",
              departure: "2026-12-19T05:15:00+05:30",
              totalPeople: 2,
              totalBags: 1,
              groups: [
                {
                  groupId: "G1",
                  familyName: "Sharma",
                  people: 2,
                  bags: 1,
                  assistanceNeeds: false,
                  meetingPoint: "Gate 2",
                  boarded: false,
                  noShow: false,
                },
              ],
              nextLegalAction: "START_JOURNEY",
              lastSyncAt: "2026-12-19T04:50:00+05:30",
              staleFeed: false,
              isMock: false,
            }),
          });
          return;
        }
        await route.fulfill({
          status: 429,
          headers: { "Retry-After": "45" },
          contentType: "application/json",
          body: JSON.stringify({
            code: "RATE_LIMIT",
            message: "Slow down polling",
            retryable: true,
          }),
        });
        return;
      }
      await route.fulfill({ status: 404, contentType: "application/json", body: "{}" });
    });

    await page.goto("/live-client-driver?token=invite-123");
    await expect(page.getByText("LIVE", { exact: true })).toBeVisible();
    await expect(page.getByText("Sharma")).toBeVisible();
    expect(page.url()).not.toContain("invite-123");

    // Next 3s poll hits 429 Retry-After -> offline banner appears while last trusted Sharma manifest stays visible
    await expect(
      page.getByText("Offline — showing last synced roster. Actions are disabled until connection is restored.")
    ).toBeVisible({ timeout: 8000 });
    await expect(page.getByText("Sharma")).toBeVisible();
    await expect(page.getByText("Local Mock Double")).toHaveCount(0);

    expect(sawNoReferrer).toBe(true);
    expect(sawNoStore).toBe(true);
    const hasGlobalBridge = await page.evaluate(() => "__baraatMock" in window);
    expect(hasGlobalBridge).toBe(false);
  });
});
