// Quick render check: load the app in Playwright's own Chromium (never your everyday browser),
// capture console errors, optionally load a sample, and save a screenshot.
//   node scripts/render_check.mjs http://localhost:8791 /tmp/gc-shot.png [sample-title]
import { chromium } from '../app/frontend/node_modules/playwright/index.mjs'

const [base = 'http://localhost:8791', shot = '/tmp/geocanvas-render.png', sample] = process.argv.slice(2)
// Playwright's own isolated Chromium. PW_CHROMIUM may point at a cached build when the exact one is missing.
const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await browser.newPage({ viewport: { width: 1600, height: 960 } })
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
await page.goto(base, { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="palette"]', { timeout: 20000 })
if (sample) {
  await page.getByRole('button', { name: 'Open' }).click()
  await page.getByRole('button', { name: new RegExp(sample) }).click()
  await page.waitForTimeout(2500)
}
const nodes = await page.locator('.gc-node').count()
const items = await page.locator('.palette-item').count()
await page.screenshot({ path: shot })
console.log(JSON.stringify({ palette_items: items, nodes, errors }, null, 1))
await browser.close()
process.exit(errors.length ? 1 : 0)
