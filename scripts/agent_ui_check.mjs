// The agent through the real chat panel in a browser: type a prompt, watch the canvas fill
// while the agent holds the lease, and wait for the turn to finish verified.
//   node scripts/agent_ui_check.mjs https://geocanvas-<id>.aws.databricksapps.com --token-profile <profile>
import { execFileSync } from 'node:child_process'
import { chromium } from '../app/frontend/node_modules/playwright/index.mjs'

const args = process.argv.slice(2)
const base = args.find((a) => a.startsWith('http')) ?? 'http://localhost:8791'
const pIdx = args.indexOf('--token-profile')
const prompt = 'Count the fatal crashes inside each Victorian SA2, then map them.'
const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await (await browser.newContext({ viewport: { width: 1600, height: 960 } })).newPage()
if (pIdx >= 0) {
  const token = JSON.parse(execFileSync('databricks', ['auth', 'token', '-p', args[pIdx + 1]])).access_token
  const origin = new URL(base).origin
  await page.route('**/*', (r) => r.request().url().startsWith(origin) ? r.continue({ headers: { ...r.request().headers(), Authorization: `Bearer ${token}` } }) : r.continue())
}
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
await page.goto(base, { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="chat-input"]')
await page.fill('[data-testid="chat-input"]', prompt)
await page.click('[data-testid="chat-send"]')
await page.waitForSelector('[data-testid="agent-banner"]', { timeout: 30000 })
let maxNodesDuringTurn = 0
let shot = false
const started = Date.now()
while (!(await page.locator('[data-testid="turn-done"]').count()) && Date.now() - started < 240000) {
  maxNodesDuringTurn = Math.max(maxNodesDuringTurn, await page.locator('.gc-node').count())
  if (maxNodesDuringTurn >= 2 && !shot) { shot = true; await page.screenshot({ path: '/tmp/geocanvas-agent-working.png' }) }
  await page.waitForTimeout(700)
}
const status = await page.locator('[data-testid="turn-done"]').getAttribute('data-status').catch(() => null)
const text = await page.locator('[data-testid="turn-done"]').innerText().catch(() => '')
const chips = await page.locator('[data-testid="tool-chip"]').allInnerTexts()
const nodes = await page.locator('.gc-node').count()
const banner = await page.locator('[data-testid="agent-banner"]').count()
const colorBy = await page.evaluate(() => { const s = window.__geocanvas.state(); return s.inspected ? s.colorBy[s.inspected] ?? null : null })
const ramp = await page.locator('[data-testid="map-ramp"]').count()
await page.waitForTimeout(1500)
await page.screenshot({ path: '/tmp/geocanvas-agent-done.png' })
await browser.close()
const ok = status === 'done' && /Checked/.test(text) && nodes >= 3 && banner === 0 && !errors.length && !!colorBy && ramp === 1
console.log(JSON.stringify({ status, verified_text: text, color_by: colorBy, ramp_shown: ramp === 1, nodes, nodes_seen_during_turn: maxNodesDuringTurn, banner_after_turn: banner, tool_chips: chips, console_errors: errors, seconds: Math.round((Date.now() - started) / 1000) }, null, 1))
console.log(ok ? 'PASS  the agent built and verified the workflow on the canvas' : 'FAIL')
process.exit(ok ? 0 : 1)
