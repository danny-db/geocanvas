// Render docs/architecture.html to docs/architecture.png with Playwright's own Chromium.
import { chromium } from '../app/frontend/node_modules/playwright/index.mjs'
import { fileURLToPath } from 'node:url'
const html = fileURLToPath(new URL('../docs/architecture.html', import.meta.url))
const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_CHROMIUM || undefined })
const page = await browser.newPage({ viewport: { width: 1400, height: 760 }, deviceScaleFactor: 2 })
await page.goto(`file://${html}`)
await page.screenshot({ path: fileURLToPath(new URL('../docs/architecture.png', import.meta.url)) })
await browser.close()
console.log('wrote docs/architecture.png')
