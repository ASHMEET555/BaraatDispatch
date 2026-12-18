import { expect, test } from "@playwright/test";

test.describe("R5 Guest Isolation, Inbox Suppression, Recovery & Mobile A11y (T10)", () => {
  test("Strips invitation token from URL & prevents cross-family leakage across Guest, 403, and 401", async ({
    page,
  }) => {
    await page.goto("/guest?token=gst-g1&scenario=normal");
    await expect(page.getByRole("heading", { name: "Sharma Family" })).toBeVisible();

    // Token must be scrubbed from browser URL immediately on exchange
    expect(page.url()).not.toContain("token=");
    expect(page.url()).not.toContain("gst-g1");

    const bodyText = await page.locator("body").innerText();
    expect(bodyText).not.toContain("Mehta");
    expect(bodyText).not.toContain("Kapoor");
    expect(bodyText).not.toContain("Gill");
    expect(bodyText).not.toContain("Cab 02");
    expect(bodyText).not.toContain("Cab 03");

    // 403 wrong scope recovery screen (with coordinator contact fallback & zero cross-family names)
    await page.goto("/guest?scenario=guest_wrong_scope_403");
    await expect(page.getByRole("heading", { name: "Access restricted" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Call coordinator" })).toHaveAttribute(
      "href",
      "tel:+91-98000-00101"
    );
    const deniedText = await page.locator("body").innerText();
    expect(deniedText).not.toContain("Sharma");
    expect(deniedText).not.toContain("Mehta");
    expect(deniedText).not.toContain("Kapoor");
    expect(deniedText).not.toContain("Gill");

    // 401 expired session recovery screen (with coordinator contact fallback & zero cross-family names)
    await page.goto("/guest?scenario=session_expired_401");
    await expect(page.getByRole("heading", { name: "Session expired" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Call coordinator" })).toHaveAttribute(
      "href",
      "tel:+91-98000-00101"
    );
    await expect(
      page.getByText("Your private pickup link has expired. Ask the wedding coordinator for a fresh invitation link.")
    ).toBeVisible();
    const expiredText = await page.locator("body").innerText();
    expect(expiredText).not.toContain("Sharma");
    expect(expiredText).not.toContain("Mehta");
  });

  test("Reassignment suppresses outdated approach instruction and Private Inbox paginates cleanly", async ({
    page,
  }) => {
    await page.goto("/guest?scenario=reassigned_suppress_old_inbox");
    await expect(page.getByRole("heading", { name: "Sharma Family" })).toBeVisible();

    await expect(page.locator("body")).not.toContainText(
      "Proceed to pickup point — your vehicle has arrived."
    );

    // Page 2 holds the superseded rev 2 item -> Load earlier updates surfaces suppression note and hides old item
    const loadEarlier = page.getByRole("button", { name: "Load earlier updates" });
    await expect(loadEarlier).toBeVisible();
    await loadEarlier.click();

    await expect(loadEarlier).toHaveCount(0);
    await expect(page.getByText("Outdated instruction suppressed after reassignment (1)")).toBeVisible();
    await expect(page.locator("section ul li")).toHaveCount(3);
  });

  test("Mobile 390x844 layout, >=44px touch targets, keyboard navigation, and EN/HI toggle preserving state", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/guest?token=gst-g1&scenario=normal");
    await expect(page.getByRole("heading", { name: "Sharma Family" })).toBeVisible();
    await expect(page.getByText("Readiness-to-pickup wait:")).toBeVisible();

    // Measure touch targets >= 44px
    const confirmBtn = page.getByRole("button", { name: "Confirm readiness" });
    const assistBtn = page.getByRole("button", { name: "Needs assistance" });
    const langBtn = page.getByRole("button", { name: "Switch to Hindi" });

    for (const btn of [confirmBtn, assistBtn, langBtn]) {
      const box = await btn.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.height).toBeGreaterThanOrEqual(44);
    }

    // Keyboard activation on Confirm readiness
    await confirmBtn.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("button", { name: /Readiness confirmed/ })).toBeVisible();

    // Switch to Hindi via keyboard & verify confirmed state + Devanagari preserved
    await langBtn.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Sharma परिवार" })).toBeVisible();
    await expect(page.getByRole("button", { name: /तैयारी पुष्ट/ })).toBeVisible();
  });
});
