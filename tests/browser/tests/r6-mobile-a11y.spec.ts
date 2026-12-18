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
});
