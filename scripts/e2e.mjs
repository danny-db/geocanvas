// P3: the drag-and-drop loop in Playwright's own Chromium (never your everyday browser).
//   node scripts/e2e.mjs http://localhost:8791
//   node scripts/e2e.mjs https://geocanvas-<id>.aws.databricksapps.com --token-profile <profile>
// Drags a reader and two transformers from the palette, wires them port to port by dragging
// handles, presses Run, waits for a feature count on every edge, opens the last node and
// requires features drawn on the map. Any console error fails the run. Parameter values are
// set through the store (setup only); everything the predicate names goes through the UI.
import { execFileSync } from 'node:child_process'
import { chromium } from '../app/frontend/node_modules/playwright/index.mjs'

const args = process.argv.slice(2)
const base = args.find((a) => a.startsWith('http')) ?? 'http://localhost:8791'
const pIdx = args.indexOf('--token-profile')
const headers = {}
if (pIdx >= 0) headers.Authorization = `Bearer ${JSON.parse(execFileSync('databricks', ['auth', 'token', '-p', args[pIdx + 1]])).access_token}`

const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const context = await browser.newContext({ viewport: { width: 1600, height: 960 } })
const page = await context.newPage()
// Like a browser session cookie, the token goes only to the app's own origin, never to tile servers.
// --offline-basemap blocks the tile server, to prove data still draws without a basemap.
if (args.includes('--offline-basemap')) await page.route('https://tiles.openfreemap.org/**', (route) => route.abort())
if (headers.Authorization) {
  const origin = new URL(base).origin
  await page.route('**/*', (route) => route.request().url().startsWith(origin)
    ? route.continue({ headers: { ...route.request().headers(), ...headers } })
    : route.continue())
}
const errors = []
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()) })
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
const step = (msg) => console.log(`  ${new Date().toISOString().slice(11, 19)} ${msg}`)
const fail = async (msg) => { await page.screenshot({ path: '/tmp/geocanvas-e2e-fail.png' }); console.log(`FAIL  ${msg} (screenshot /tmp/geocanvas-e2e-fail.png)`); if (errors.length) console.log(`  console errors:\n  ${errors.slice(0, 8).join('\n  ')}`); await browser.close(); process.exit(1) }

await page.goto(base, { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="palette"]', { timeout: 30000 })
step('app loaded')

const canvas = page.locator('[data-testid="canvas"]')
const box = await canvas.boundingBox()
async function drop(kind, x, y) {
  const before = await page.evaluate(() => Object.keys(window.__geocanvas.state().doc.nodes ?? {}))
  await page.locator(`[data-testid="palette-${kind}"]`).dragTo(canvas, { targetPosition: { x, y } })
  await page.waitForFunction((n) => Object.keys(window.__geocanvas.state().doc.nodes ?? {}).length > n, before.length, { timeout: 8000 })
  const after = await page.evaluate(() => Object.keys(window.__geocanvas.state().doc.nodes ?? {}))
  return after.find((id) => !before.includes(id))
}
const setParams = (id, params) => page.evaluate(([id, params]) => window.__geocanvas.store.dispatch([{ op: 'set_params', id, params }], { kind: 'human' }, 'e2e setup'), [id, params])
// A dropped node opens its parameter panel over the canvas; close it as a user would.
const closePanel = async () => { const b = page.getByRole('button', { name: 'Close parameters' }); if (await b.isVisible().catch(() => false)) await b.click() }

const reader = await drop('read_table', 160, box.height / 2 - 60)
if (!reader) await fail('dragging Read Table onto the canvas created no node')
const schema = await page.evaluate(() => window.__geocanvas.state().me?.write_schema)  // the demo layers live in the write schema
await setParams(reader, { table: `${schema}.vic_road_crashes`, filter: "lga_name = 'MELBOURNE'" })
await closePanel()
const test = await drop('test_condition', 480, box.height / 2 - 60)
await setParams(test, { condition: 'total_persons >= 3' })
await closePanel()
const buffer = await drop('buffer', 800, box.height / 2 - 60)
await setParams(buffer, { distance: '25 m' })
await closePanel()
step(`dropped ${reader}, ${test}, ${buffer}`)

async function wire(fromNode, fromPort, toNode, toPort) {
  const src = page.locator(`[data-testid="node-${fromNode}"] .react-flow__handle.source[data-handleid="${fromPort}"]`)
  const dst = page.locator(`[data-testid="node-${toNode}"] .react-flow__handle.target[data-handleid="${toPort}"]`)
  await src.dragTo(dst)
}
await page.evaluate(() => window.dispatchEvent(new Event('resize')))
await wire(reader, 'out', test, 'in')
await wire(test, 'passed', buffer, 'in')
const edges = await page.evaluate(() => (window.__geocanvas.state().doc.edges ?? []).map((e) => `${e.from}>${e.to}`))
if (edges.length !== 2) await fail(`expected 2 edges after wiring, got ${JSON.stringify(edges)}`)
step(`wired ${edges.join(', ')}`)

await page.waitForFunction(() => !window.__geocanvas.state().compiling && window.__geocanvas.state().compile && !(window.__geocanvas.state().compile.diagnostics ?? []).some((d) => d.severity === 'error'), null, { timeout: 30000 })
await page.locator('[data-testid="run-button"]').click()
try {
  await page.waitForFunction(() => document.querySelectorAll('[data-testid="edge-count"]').length >= 2, null, { timeout: 90000 })
} catch { await fail('no feature count appeared on every edge after Run') }
const labels = await page.locator('[data-testid="edge-count"]').allInnerTexts()
const bad = await page.locator('[data-testid="edge-count"].err').count()
if (bad) await fail(`an edge shows an error: ${labels.join(', ')}`)
step(`edge counts: ${labels.join(', ')}`)

await page.locator(`[data-testid="node-${buffer}"]`).click()
try {
  await page.waitForFunction(() => Number(document.querySelector('[data-testid="map"]')?.getAttribute('data-feature-count') ?? 0) > 0, null, { timeout: 60000 })
  await page.waitForFunction(() => (window.__geocanvas_map?.queryRenderedFeatures?.() ?? []).length > 0, null, { timeout: 30000 })
} catch { await fail('the map drew no features for the buffered port') }
const drawn = await page.evaluate(() => window.__geocanvas_map.queryRenderedFeatures().length)
step(`map drew ${drawn} rendered features`)
await page.screenshot({ path: '/tmp/geocanvas-e2e.png' })

const real = errors.filter((e) => !/favicon/.test(e) && !(args.includes('--offline-basemap') && /ERR_FAILED/.test(e)))
await browser.close()
if (real.length) { console.log(`FAIL  console errors:\n  ${real.join('\n  ')}`); process.exit(1) }
console.log(`PASS  P3: dragged 3 nodes, wired 2 edges, counts on every edge (${labels.join(', ')}), ${drawn} features drawn, 0 console errors. Screenshot /tmp/geocanvas-e2e.png`)
