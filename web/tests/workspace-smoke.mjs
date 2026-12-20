import {createRequire} from 'node:module'
import {existsSync} from 'node:fs'

const require = createRequire(new URL('../../tests/browser/package.json', import.meta.url))
const {chromium, expect} = require('@playwright/test')
const channel = process.platform === 'win32' && !existsSync(chromium.executablePath()) ? 'msedge' : undefined
const browser = await chromium.launch({channel})
const baseURL = process.env.SHELL_BASE_URL ?? 'http://127.0.0.1:5192'

try {
  const context = await browser.newContext({baseURL})
  const page = await context.newPage()
  const failures = []
  page.on('pageerror', error => failures.push(error.message))
  async function fill(fields) {
    for (const [label, value] of Object.entries(fields)) await page.getByLabel(label, {exact: true}).fill(value)
  }
  async function noOverflow() {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  }
  for (const [width, height] of [[360, 640], [390, 844], [1280, 800]]) {
    await page.setViewportSize({width, height})
    await page.goto('/')
    await expect(page.getByRole('heading', {level: 1})).toContainText('Every guest picked up')
    await noOverflow()
  }
  await page.getByRole('link', {name: 'Open road map',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Ananya & Aryan Wedding'})).toBeVisible()
  await expect(page.locator('.road-panel').getByText(/min driving/)).toBeVisible()
  await page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'Arrivals'}).click()
  await expect(page.locator('.journey')).toHaveCount(2)
  await expect(page.getByRole('button',{name:'Check live status'})).toHaveCount(2)
  await expect(page.locator('.journey').filter({hasText:'IX2226'})).toContainText('Aviationstack')

  await page.goto('/')
  await page.getByRole('link', {name: 'Create your wedding'}).click()
  await fill({'Wedding name': 'Mehta Wedding', City: 'Delhi', 'Venue or hotel address': 'The Ashok',
    'Railway station': 'NDLS', 'Airport terminal': 'DEL T3'})
  await page.getByRole('button', {name: 'Continue to fleet'}).click()
  await fill({'Cab name or plate': 'DL Cab 01', 'Driver name': 'Arun', 'Passenger seats': '4',
    'Bag slots': '3', 'Available from': '2026-12-20T05:00'})
  await page.getByRole('button', {name: 'Add cab'}).click()
  await page.getByRole('button', {name: 'Continue', exact: true}).click()
  const fields = {'Family name': 'Kapoor', People: '2', Bags: '1', 'Train or flight number': '12919',
    'Scheduled arrival': '2026-12-20T05:15', 'Pickup gate': 'Gate 4'}
  await fill(fields)
  await page.getByRole('button', {name: 'Add family'}).click()
  await fill({...fields, 'Family name': 'Gill'})
  await page.getByLabel('Wheelchair assistance needed').check()
  await page.getByRole('button', {name: 'Add family'}).click()
  await page.getByRole('button', {name: 'Continue', exact: true}).click()
  await fill({'Coordinator name': 'Simran', 'Contact number': '0123456789'})
  await page.getByRole('button', {name: 'Add coordinator'}).click()
  await page.getByRole('button', {name: 'Generate itinerary'}).click()
  await expect(page.locator('.workspace-runs')).toContainText('Kapoor')
  await expect(page.locator('.unassigned')).toContainText('Gill')
  await page.getByRole('button', {name: 'Save wedding'}).click()
  await expect(page.getByRole('status')).toContainText('Revision 1 saved')
  await page.reload()
  await expect(page.getByRole('heading', {name: 'Mehta Wedding'})).toBeVisible()
  const mirror = await context.newPage()
  await mirror.goto(page.url())
  await page.getByLabel('View as').selectOption('Guest')
  await page.getByLabel('Family', {exact: true}).selectOption({label: 'Kapoor'})
  await expect(page.locator('.workspace-runs')).toContainText('Kapoor')
  await expect(page.locator('.workspace-runs')).not.toContainText('Gill')
  await page.getByLabel('View as').selectOption('Arrivals')
  await expect(page.locator('.journey')).toHaveCount(1)
  await page.route('**/__workspace_arrival?**',route=>route.fulfill({json:{observation:{status:'DELAYED',eta:'2026-12-20T05:28:00+05:30',checked:'2026-12-20T05:15:00+05:30'},source:'Live observation',message:''}}))
  await page.getByRole('button',{name:'Check live status'}).click()
  await expect(page.getByText('Live observation', {exact:false})).toBeVisible()
  await page.getByRole('button',{name:'Apply provider update'}).click()
  await expect(page.getByText('Pickup plan updated.')).toBeVisible()
  await expect(mirror.locator('.workspace-runs')).toContainText('5:38')
  await page.getByLabel('View as').selectOption('Map')
  await expect(page.locator('.leaflet-container')).toBeVisible()
  await page.getByText('Map locations',{exact:true}).click()
  await page.getByLabel('Latitude',{exact:true}).nth(0).fill('28.6423')
  await page.getByLabel('Longitude',{exact:true}).nth(0).fill('77.2196')
  await page.getByLabel('Latitude',{exact:true}).nth(2).fill('28.5974')
  await page.getByLabel('Longitude',{exact:true}).nth(2).fill('77.1981')
  await page.getByRole('button',{name:'Save map locations'}).click()
  await expect(page.getByText('Map locations saved.')).toBeVisible()
  await page.getByRole('button',{name:'Show road route'}).click()
  await expect(page.locator('.road-panel').getByText(/min driving/)).toBeVisible()
  await expect(page.locator('.leaflet-overlay-pane path').first()).toBeVisible()
  await page.getByRole('button', {name: 'Wedding details'}).click()
  await fill({'Wedding name': 'Mehta Reception'})
  await page.getByRole('button', {name: 'Continue to fleet'}).click()
  await page.getByRole('button', {name: 'Pickup itinerary', exact: true}).click()
  await page.getByRole('button', {name: 'Save wedding'}).click()
  await expect(mirror.getByRole('heading', {name: 'Mehta Reception'})).toBeVisible()
  for (const [width, height] of [[360, 640], [390, 844], [1280, 800]]) {
    await page.setViewportSize({width, height})
    await noOverflow()
  }
  expect(failures).toEqual([])
  console.log('Workspace smoke passed at 360, 390 and 1280 px.')
} finally {
  await browser.close()
}
