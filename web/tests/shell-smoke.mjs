import { createRequire } from 'node:module'
import { existsSync } from 'node:fs'

// Use the existing browser harness dependency without adding it to the web build.
const require = createRequire(new URL('../../tests/browser/package.json', import.meta.url))
const { chromium, expect } = require('@playwright/test')
const channel = process.env.PLAYWRIGHT_CHANNEL ||
  (process.platform === 'win32' && !existsSync(chromium.executablePath()) ? 'msedge' : undefined)
const baseURL = process.env.SHELL_BASE_URL ?? 'http://127.0.0.1:5186'
const browser = await chromium.launch({ channel })

try {
  const context = await browser.newContext({ baseURL, viewport: { width: 390, height: 844 } })
  const coordinator = await context.newPage()
  const driver = await context.newPage()
  const guest = await context.newPage()

  await coordinator.goto('/')
  await expect(coordinator.getByRole('heading', { name: 'Pickup timeline' })).toBeVisible()
  await expect(coordinator.getByText('Revision 1', { exact: true })).toBeVisible()
  await expect(coordinator.getByRole('article', { name: 'Cab 01' })).toContainText('Mehta')
  await expect(coordinator.getByText('Train Feed', { exact: true })).toBeVisible()
  await expect(coordinator.getByText('Flight Feed', { exact: true })).toBeVisible()

  await driver.goto('/driver')
  await expect(driver.getByRole('article', { name: 'Driver Dispatch Card' })).toBeVisible()
  await guest.goto('/guest?token=gst-g1')
  await expect(guest.getByRole('article', { name: 'Private Family Pickup' })).toBeVisible()
  await expect(guest).toHaveURL(/\/guest$/)
  await expect(guest.locator('main')).not.toContainText('Mehta')

  // The packaged app must converge across tabs without test-harness controls.
  const delay = coordinator.getByRole('button', { name: 'Apply +45 min fog delay' })
  await delay.click()
  await expect(delay).toBeDisabled()
  await expect(coordinator.getByRole('article', { name: 'Cab 02' })).toContainText('Mehta')
  await expect(driver.getByText(/Gate 4/).first()).toBeVisible({ timeout: 10000 })
  await driver.getByRole('button', { name: 'Start journey' }).click()
  await driver.getByRole('button', { name: 'Arrived' }).click()
  await expect(coordinator.getByRole('article', { name: 'Cab 01' })).toContainText('Roster locked')
  await expect(coordinator.getByText('Revision 4', { exact: true })).toBeVisible()
  await expect(guest.getByRole('status').filter({ hasText: 'Proceed to pickup point' })).toContainText('Gate 4', { timeout: 10000 })
  await expect(guest.locator('section ul li').filter({ hasText: 'Proceed to pickup point' })).toHaveCount(1)

  await driver.getByRole('button', { name: 'Report issue' }).click()
  await driver.getByLabel('Issue category').selectOption('TRAFFIC_BLOCK')
  await driver.getByRole('button', { name: 'Submit issue & handoff note' }).click()
  await coordinator.getByRole('button', { name: 'Record demo handoff to Cab 02' }).click()
  await expect(driver.getByText('Handoff recorded by coordinator')).toBeVisible({ timeout: 10000 })
  await expect(coordinator.getByRole('article', { name: 'Cab 01' })).toContainText('Roster locked')

  await coordinator.getByLabel('Feed fixture').selectOption('fault_rate_limit_429')
  await coordinator.getByRole('button', { name: 'Reset demo with feed fixture' }).click()
  await expect(coordinator.getByText('Rate Limited', { exact: true })).toBeVisible()
  await expect(coordinator.getByText('Healthy', { exact: true })).toBeVisible()
  await expect(coordinator.getByText('Revision 1', { exact: true })).toBeVisible()
  const arrivals = await context.newPage()
  await arrivals.goto('/health')
  await expect(arrivals.getByText('Rate Limited', { exact: true })).toBeVisible()

  const planner = await context.newPage()
  await planner.goto('/simulator')
  await planner.getByLabel('Simulation').selectOption('driver-first')
  await planner.getByRole('button', { name: 'Run simulation' }).click()
  await expect(planner.getByText('Mehta · Cab 01 → Cab 03', { exact: false })).toBeVisible()
  await expect(coordinator.getByText('Revision 1', { exact: true })).toBeVisible()
  await expect(coordinator.getByRole('article', { name: 'Cab 01' })).toContainText('Mehta')

  // Starting on the original roster must block the coordinator's canned reassignment.
  await coordinator.getByRole('button', { name: 'Reset demo', exact: true }).click()
  await driver.reload()
  await driver.getByRole('button', { name: 'Start journey' }).click()
  await expect(coordinator.getByRole('article', { name: 'Cab 01' })).toContainText('Roster locked')
  await expect(delay).toBeDisabled()
  await expect(coordinator.getByRole('article', { name: 'Cab 01' })).toContainText('Mehta')

  for (const page of [coordinator, driver, guest, arrivals, planner]) {
    await expect(page.getByRole('navigation', { name: 'Demo views' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  }
  console.log('Passed: three-tab pickup, scoped guest, handoff, feed fault, isolated replay, and mobile layout.')
} finally {
  await browser.close()
}
