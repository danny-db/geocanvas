// Screenshots for the user guide (docs/), taken from a running GeoCanvas over the demo layers.
//   node scripts/docs_screenshots.mjs http://localhost:8791
//   node scripts/docs_screenshots.mjs https://geocanvas-<id>.aws.databricksapps.com --token-profile <profile> [--only buffer,clip]
// Each shot loads a small workflow, runs it on the warehouse, opens one node's parameters, inspects one
// of its outputs and saves part of the screen to docs/images/ (WebP when cwebp is installed, else PNG).
// Before every capture the signed-in email becomes you@example.com and the demo catalog reads as `main`,
// matching setup/01_demo_data.sql. Uses Playwright's own Chromium; PW_CHROMIUM may point at a cached build.
import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, rmSync, copyFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '../app/frontend/node_modules/playwright/index.mjs'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const outDir = join(root, 'docs', 'images')
const args = process.argv.slice(2)
const base = args.find((a) => a.startsWith('http')) ?? 'http://localhost:8791'
const opt = (name) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : undefined }
const only = opt('--only')?.split(',')
const profile = opt('--token-profile')
const webp = (() => { try { execFileSync('cwebp', ['-version'], { stdio: 'ignore' }); return true } catch { return false } })()

const browser = await chromium.launch({ headless: true, executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const context = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1.5 })
const page = await context.newPage()
if (profile) {
  // Like a browser session cookie, the token goes only to the app's own origin, never to the tile server.
  const token = JSON.parse(execFileSync('databricks', ['auth', 'token', '-p', profile])).access_token
  const origin = new URL(base).origin
  await page.route('**/*', (r) => r.request().url().startsWith(origin)
    ? r.continue({ headers: { ...r.request().headers(), Authorization: `Bearer ${token}` } })
    : r.continue())
}
await page.goto(base, { waitUntil: 'networkidle' })
await page.waitForSelector('[data-testid="palette"]', { timeout: 30000 })
// Run's 'Counted N ports' notice would cover the inspector in every image
await page.addStyleTag({ content: '.notice { display: none !important; }' })
const T = await page.evaluate(() => window.__geocanvas.state().me?.write_schema)  // the demo layers live in the write schema
const catalog = T.split('.')[0]
const tmp = mkdtempSync(join(tmpdir(), 'geocanvas-docs-'))
const log = (msg) => console.log(`  ${new Date().toISOString().slice(11, 19)} ${msg}`)

// ---------------------------------------------------------------- building blocks for the workflows
const table = (name, filter, extra = {}) => ({ kind: 'read_table', params: { table: `${T}.${name}`, ...(filter ? { filter } : {}), ...extra } })
const crashes = (filter = "lga_name = 'MELBOURNE'") => table('vic_road_crashes', filter)
const at = (node, x, y = 60) => ({ ...node, position: { x, y } })
const node = (kind, params = {}) => ({ kind, params })
const edge = (from, to) => ({ from, to })
const CBD = 'POLYGON((144.9533 -37.8075, 144.9733 -37.8075, 144.9733 -37.8205, 144.9533 -37.8205, 144.9533 -37.8075))'

// ---------------------------------------------------------------- one entry per image
// focus: the node whose parameters are open. port: the output to inspect (its label on the node).
// tab: map (default), table or sql. colorBy: attribute that shades the map. region: work (canvas,
// parameters and inspector), canvas, inspector or full.
const SHOTS = [
  // Sources
  { name: 'transformers/create_features', title: 'Study area and landmarks', focus: 'places', nodes: {
      places: at(node('create_features', { features: [
        { wkt: CBD, attributes: { name: 'CBD study area' } },
        { wkt: 'POINT(144.9671 -37.8183)', attributes: { name: 'Federation Square' } },
        { wkt: 'POINT(144.9631 -37.8136)', attributes: { name: 'Flinders Street Station' } }] }), 40) } },
  { name: 'transformers/read_table', title: 'Crashes in the City of Melbourne', focus: 'crashes', nodes: { crashes: at(crashes(), 40) } },
  // Attributes
  { name: 'transformers/calculate', title: 'People hurt in each crash', focus: 'hurt', tab: 'table', nodes: {
      crashes: at(crashes(), 0), slim: at(node('keep_attributes', { attributes: ['accident_date', 'fatalities', 'serious_injuries', 'light_condition'] }), 270),
      hurt: at(node('calculate', { attributes: [{ name: 'people_hurt', expression: 'fatalities + serious_injuries' }, { name: 'after_dark', expression: "light_condition <> 'Day'" }] }), 540) },
    edges: [edge('crashes.out', 'slim.in'), edge('slim.out', 'hurt.in')] },
  { name: 'transformers/keep_attributes', title: 'Just the columns we need', focus: 'slim', tab: 'table', nodes: {
      crashes: at(crashes(), 40), slim: at(node('keep_attributes', { attributes: ['accident_date', 'severity', 'road_name'] }), 330) },
    edges: [edge('crashes.out', 'slim.in')] },
  { name: 'transformers/number_rows', title: 'Crashes numbered along each road', focus: 'nth', tab: 'table', nodes: {
      crashes: at(crashes("road_name IN ('COLLINS', 'BOURKE', 'SWANSTON', 'ELIZABETH', 'KING') AND lga_name = 'MELBOURNE'"), 0), slim: at(node('keep_attributes', { attributes: ['road_name', 'accident_date', 'severity'] }), 270),
      nth: at(node('number_rows', { attribute: 'nth_on_road', order_by: [{ attribute: 'accident_date' }], group_by: ['road_name'] }), 540) },
    edges: [edge('crashes.out', 'slim.in'), edge('slim.out', 'nth.in')] },
  { name: 'transformers/remove_attributes', title: 'Drop the road-user counts', focus: 'drop', tab: 'table', nodes: {
      crashes: at(crashes(), 40), drop: at(node('remove_attributes', { attributes: ['pedestrians', 'bicyclists', 'motorcyclists', 'dtp_region', 'accident_type'] }), 330) },
    edges: [edge('crashes.out', 'drop.in')] },
  { name: 'transformers/rename_attributes', title: 'Friendlier column names', focus: 'names', tab: 'table', nodes: {
      crashes: at(crashes(), 0), slim: at(node('keep_attributes', { attributes: ['accident_no', 'lga_name', 'severity'] }), 270),
      names: at(node('rename_attributes', { renames: [{ attribute: 'accident_no', new_name: 'crash_id' }, { attribute: 'lga_name', new_name: 'council' }] }), 540) },
    edges: [edge('crashes.out', 'slim.in'), edge('slim.out', 'names.in')] },
  // Filters and routing
  { name: 'transformers/filter_by_location', title: 'Crashes inside Fitzroy', focus: 'inside', port: 'Passed', nodes: {
      crashes: at(crashes("lga_name = 'YARRA'"), 0, 20), fitzroy: at(table('melbourne_localities', "locality = 'FITZROY'"), 0, 270),
      inside: at(node('filter_by_location', { predicate: 'within' }), 330, 110) },
    edges: [edge('crashes.out', 'inside.candidate'), edge('fitzroy.out', 'inside.filter')] },
  { name: 'transformers/remove_duplicates', title: 'The first crash on each road', focus: 'first', port: 'Unique', nodes: {
      crashes: at(crashes(), 40), first: at(node('remove_duplicates', { keys: ['road_name'], order_by: [{ attribute: 'accident_date' }] }), 330) },
    edges: [edge('crashes.out', 'first.in')] },
  { name: 'transformers/route_by_conditions', title: 'Fatal and serious crashes', focus: 'route', port: 'serious', nodes: {
      crashes: at(crashes(), 40), route: at(node('route_by_conditions', { routes: [{ port: 'fatal', condition: "severity = 'Fatal accident'" }, { port: 'serious', condition: "severity = 'Serious injury accident'" }] }), 330) },
    edges: [edge('crashes.out', 'route.in')] },
  { name: 'transformers/sample_rows', title: 'A random sample of crashes', focus: 'sample', nodes: {
      crashes: at(crashes(), 40), sample: at(node('sample_rows', { count: 200, mode: 'random', seed: 1 }), 330) },
    edges: [edge('crashes.out', 'sample.in')] },
  { name: 'transformers/split_by_geometry_type', title: 'Points, lines and areas apart', focus: 'kinds', port: 'Lines', nodes: {
      places: at(node('create_features', { features: [
        { wkt: CBD, attributes: { name: 'CBD study area' } },
        { wkt: 'LINESTRING(144.9668 -37.8169, 144.9640 -37.8106, 144.9611 -37.8040)', attributes: { name: 'Swanston Street walk' } },
        { wkt: 'POINT(144.9631 -37.8136)', attributes: { name: 'Flinders Street Station' } }] }), 40),
      kinds: at(node('split_by_geometry_type'), 330) },
    edges: [edge('places.out', 'kinds.in')] },
  { name: 'transformers/split_by_value', title: 'Day and night crashes', focus: 'light', port: 'night', nodes: {
      crashes: at(crashes(), 40), light: at(node('split_by_value', { attribute: 'light_condition', values: [
        { port: 'day', value: 'Day' }, { port: 'night', value: 'Dark Street lights on' }, { port: 'night', value: 'Dark No street lights' }] }), 330) },
    edges: [edge('crashes.out', 'light.in')] },
  { name: 'transformers/test_condition', title: 'Fatal crashes', focus: 'fatal', port: 'Passed', nodes: {
      crashes: at(crashes(null), 40), fatal: at(node('test_condition', { condition: "severity = 'Fatal accident'" }), 330) },
    edges: [edge('crashes.out', 'fatal.in')] },
  // Aggregate
  { name: 'transformers/summary_statistics', title: 'Crashes and deaths per council', focus: 'stats', tab: 'table', nodes: {
      crashes: at(crashes(null), 40), stats: at(node('summary_statistics', { group_by: ['lga_name'], statistics: [{ statistic: 'count', output: 'crashes' }, { attribute: 'fatalities', statistic: 'sum', output: 'deaths' }] }), 330) },
    edges: [edge('crashes.out', 'stats.in')] },
  // Joins
  { name: 'transformers/join', title: 'Each crash with its road total', focus: 'join', tab: 'table', nodes: {
      crashes: at(table('vic_road_crashes', "lga_name = 'MELBOURNE'", { columns: ['accident_no', 'road_name', 'severity'] }), 0, 20), per_road: at(node('summary_statistics', { group_by: ['road_name'], statistics: [{ statistic: 'count', output: 'crashes_on_road' }] }), 0, 270),
      join: at(node('join', { keys: [{ left: 'road_name', right: 'road_name' }] }), 330, 110) },
    edges: [edge('crashes.out', 'join.left'), edge('crashes.out', 'per_road.in'), edge('per_road.out', 'join.right')] },
  { name: 'transformers/nearest_neighbour', title: 'The road nearest each crash', focus: 'nearest', tab: 'table', nodes: {
      crashes: at(table('vic_road_crashes', "lga_name = 'MELBOURNE'", { columns: ['accident_no', 'severity'] }), 0, 20), roads: at(table('melbourne_roads', null, { columns: ['road_name', 'road_class'] }), 0, 270),
      nearest: at(node('nearest_neighbour', { max_distance: '20 m', k: 1 }), 330, 110) },
    edges: [edge('crashes.out', 'nearest.base'), edge('roads.out', 'nearest.candidate')] },
  { name: 'transformers/spatial_join', title: 'Crashes counted per suburb', focus: 'count', colorBy: 'match_count', nodes: {
      suburbs: at(table('melbourne_localities'), 0, 20), crashes: at(crashes(null), 0, 270),
      count: at(node('spatial_join', { predicate: 'contains', mode: 'count' }), 330, 110) },
    edges: [edge('suburbs.out', 'count.left'), edge('crashes.out', 'count.right')] },
  // Geometry
  { name: 'transformers/buffer', title: '100 m either side of Swanston Street', focus: 'corridor', nodes: {
      roads: at(table('melbourne_roads', "road_name = 'SWANSTON STREET'"), 40), corridor: at(node('buffer', { distance: '100 m', dissolve_all: true }), 330) },
    edges: [edge('roads.out', 'corridor.in')] },
  { name: 'transformers/centre_point', title: 'A label point for each suburb', focus: 'centres', nodes: {
      suburbs: at(table('melbourne_localities'), 40), centres: at(node('centre_point', { method: 'point_on_surface' }), 330) },
    edges: [edge('suburbs.out', 'centres.in')] },
  { name: 'transformers/clip', title: 'Roads inside Fitzroy and Collingwood', focus: 'clip', port: 'Inside', nodes: {
      roads: at(table('melbourne_roads'), 0, 20), area: at(table('melbourne_localities', "locality IN ('FITZROY', 'COLLINGWOOD')"), 0, 270),
      clip: at(node('clip'), 330, 110) },
    edges: [edge('roads.out', 'clip.candidate'), edge('area.out', 'clip.clipper')] },
  { name: 'transformers/dissolve', title: 'SA2s merged into SA4 regions', focus: 'regions', colorBy: 'sa2s', nodes: {
      sa2: at(table('vic_sa2'), 40), regions: at(node('dissolve', { group_by: ['sa4_name'], how: 'union', statistics: [{ statistic: 'count', name: 'sa2s' }, { attribute: 'area_km2', statistic: 'sum', name: 'area_km2' }] }), 330) },
    edges: [edge('sa2.out', 'regions.in')] },
  { name: 'transformers/explode_parts', title: 'Two parks stored as one feature', focus: 'parts', nodes: {
      parks: at(node('create_features', { features: [{ wkt: 'MULTIPOLYGON(((144.9430 -37.7800, 144.9560 -37.7800, 144.9560 -37.7920, 144.9430 -37.7920, 144.9430 -37.7800)), ((144.9600 -37.7780, 144.9680 -37.7780, 144.9680 -37.7870, 144.9600 -37.7870, 144.9600 -37.7780)))', attributes: { name: 'Parks' } }] }), 40),
      parts: at(node('explode_parts'), 330) },
    edges: [edge('parks.out', 'parts.in')] },
  { name: 'transformers/hull', title: 'The footprint of crashes by severity', focus: 'outline', nodes: {
      crashes: at(crashes("lga_name = 'YARRA'"), 40), outline: at(node('hull', { method: 'concave', length_ratio: 0.3, group_by: ['severity'] }), 330) },
    edges: [edge('crashes.out', 'outline.in')] },
  { name: 'transformers/reproject', title: 'Suburbs in GDA2020 / MGA zone 55', focus: 'mga', inspect: ['xy', 'Calculated'], tab: 'table', nodes: {
      suburbs: at(table('melbourne_localities'), 0), mga: at(node('reproject', { srid: 7855 }), 270),
      xy: at(node('calculate', { attributes: [{ name: 'easting', expression: 'round(ST_X(ST_PointOnSurface(geom)))' }, { name: 'northing', expression: 'round(ST_Y(ST_PointOnSurface(geom)))' }] }), 540) },
    edges: [edge('suburbs.out', 'mga.in'), edge('mga.out', 'xy.in')] },
  { name: 'transformers/set_crs', title: 'MGA metres that arrived labelled as 4326', focus: 'label', nodes: {
      typed: at(node('create_features', { srid: 4326, features: [{ wkt: 'POINT(321068 5812398)', attributes: { name: 'Flinders Street Station' } }] }), 40),
      label: at(node('set_crs', { srid: 7855 }), 330) },
    edges: [edge('typed.out', 'label.in')] },
  { name: 'transformers/simplify', title: 'Lighter SA2 boundaries', focus: 'lighter', nodes: {
      sa2: at(table('vic_sa2', "sa4_name = 'Melbourne - Inner'"), 40), lighter: at(node('simplify', { tolerance: '150 m' }), 330) },
    edges: [edge('sa2.out', 'lighter.in')] },
  { name: 'transformers/validate_geometry', title: 'Find and repair a bow tie', focus: 'check', port: 'Repaired', nodes: {
      shapes: at(node('create_features', { features: [
        { wkt: 'POLYGON((144.950 -37.800, 144.970 -37.800, 144.970 -37.815, 144.950 -37.815, 144.950 -37.800))', attributes: { name: 'square' } },
        { wkt: 'POLYGON((144.980 -37.800, 145.000 -37.815, 145.000 -37.800, 144.980 -37.815, 144.980 -37.800))', attributes: { name: 'bow tie' } }] }), 40),
      check: at(node('validate_geometry'), 330) },
    edges: [edge('shapes.out', 'check.in')] },
  // Measure and grids
  { name: 'transformers/measure', title: 'Suburb areas in hectares', focus: 'area', inspect: ['tidy', 'Calculated'], colorBy: 'area_ha', nodes: {
      suburbs: at(table('melbourne_localities'), 0), area: at(node('measure', { what: 'area', unit: 'ha', name: 'area_ha' }), 270),
      tidy: at(node('calculate', { attributes: [{ name: 'area_ha', expression: 'round(area_ha, 1)' }] }), 540) },
    edges: [edge('suburbs.out', 'area.in'), edge('area.out', 'tidy.in')] },
  { name: 'transformers/h3_cells', title: 'Crash hotspots on an H3 grid', focus: 'cells', inspect: ['hotspots', 'Summary'], colorBy: 'crashes', nodes: {
      crashes: at(crashes(), 0), cells: at(node('h3_cells', { mode: 'point', resolution: 9, geometry: 'cell' }), 270),
      hotspots: at(node('summary_statistics', { group_by: ['h3_cell'], statistics: [{ statistic: 'count', output: 'crashes' }], geometry: 'union' }), 540) },
    edges: [edge('crashes.out', 'cells.in'), edge('cells.out', 'hotspots.in')] },
  // Outputs
  { name: 'transformers/write_table', title: 'Save the fatal crashes as a table', focus: 'save', region: 'full', inspect: ['fatal', 'Passed'], nodes: {
      crashes: at(crashes(null), 0), fatal: at(node('test_condition', { condition: "severity = 'Fatal accident'" }), 270),
      save: at(node('write_table', { table: 'fatal_crashes', mode: 'replace' }), 540) },
    edges: [edge('crashes.out', 'fatal.in'), edge('fatal.passed', 'save.in')] },
  // ---- guide pages
  { name: 'guide/overview', title: 'Crashes counted per suburb', region: 'full', focus: 'count', colorBy: 'match_count', nodes: {
      suburbs: at(table('melbourne_localities'), 0, 20), crashes: at(crashes(null), 0, 230),
      count: at(node('spatial_join', { predicate: 'contains', mode: 'count' }), 330, 110) },
    edges: [edge('suburbs.out', 'count.left'), edge('crashes.out', 'count.right')],
    marks: [{ sel: '[data-testid="palette"]', n: 1, dx: 205, dy: 12 }, { sel: '[data-testid="canvas"]', n: 2, dx: 300, dy: 10 },
      { sel: '[data-testid="node-panel"]', n: 3, dx: 250, dy: 14 }, { sel: '[data-testid="inspector"]', n: 4, dx: 520, dy: 4 },
      { sel: '[data-testid="chat"]', n: 5, dx: 180, dy: 345 }, { sel: '[data-testid="run-button"]', n: 6, dx: 4, dy: 42 }] },
  { name: 'guide/add-read-table', title: 'Untitled workflow', region: 'canvas', noRun: true, tab: 'none', nodes: {},
    prepare: async () => {
      const canvas = page.locator('[data-testid="canvas"]')
      const box = await canvas.boundingBox()
      await page.locator('[data-testid="palette-read_table"]').dragTo(canvas, { targetPosition: { x: 200, y: box.height / 2 - 80 } })
      await page.waitForSelector('[data-testid="param-table"] input', { timeout: 10000 })
    },
    act: async () => {
      await page.fill('[data-testid="param-table"] input', 'geocanvas')
      await page.waitForSelector(".np-combo-list li:has-text('vic_road_crashes')", { timeout: 30000 })
      await page.waitForTimeout(800)
    } },
  { name: 'guide/condition-hints', title: 'Fatal crashes', region: 'canvas', noRun: true, tab: 'none', focus: 'fatal', nodes: {
      crashes: at(crashes(null), 40), fatal: at(node('test_condition', { condition: "speed_zone = '100 km/hr'" }), 330) },
    edges: [edge('crashes.out', 'fatal.in')],
    act: async () => {
      await page.fill('[data-testid="param-condition"] textarea', 'sev')
      await page.waitForSelector(".np-hint.attr:has-text('severity')", { timeout: 30000 })
      await page.waitForTimeout(600)
    } },
  { name: 'guide/run-counts', title: 'Fatal crashes', region: 'canvas', tab: 'none', nodes: {
      crashes: at(crashes(null), 40), fatal: at(node('test_condition', { condition: "severity = 'Fatal accident'" }), 330) },
    edges: [edge('crashes.out', 'fatal.in')] },
  ...['map', 'table', 'sql'].map((tab) => ({ name: `guide/inspect-${tab}`, title: 'Fatal crashes', region: 'inspector', tab, inspect: ['fatal', 'Passed'], nodes: {
      crashes: at(crashes(null), 40), fatal: at(node('test_condition', { condition: "severity = 'Fatal accident'" }), 330) },
    edges: [edge('crashes.out', 'fatal.in')] })),
  { name: 'guide/export-script', title: 'Fatal crashes to a table', region: 'inspector', tab: 'sql', inspect: ['fatal', 'Passed'], nodes: {
      crashes: at(crashes(null), 0), fatal: at(node('test_condition', { condition: "severity = 'Fatal accident'" }), 270),
      save: at(node('write_table', { table: 'fatal_crashes', mode: 'replace' }), 540) },
    edges: [edge('crashes.out', 'fatal.in'), edge('fatal.passed', 'save.in')],
    act: async () => {
      await page.click('[data-testid="sql-script"]')
      await page.waitForFunction(() => document.querySelector('[data-testid="sql"]')?.textContent?.includes('CREATE'), null, { timeout: 30000 })
      await page.waitForTimeout(600)
    } },
  { name: 'guide/crs-mismatch', title: 'Roads in a study area', region: 'canvas', noRun: true, tab: 'none', focus: 'clip', nodes: {
      roads: at(table('melbourne_roads'), 0, 20),
      area: at(node('create_features', { srid: 7855, features: [{ wkt: 'POLYGON((321500 5813900, 322500 5813900, 322500 5815000, 321500 5815000, 321500 5813900))', attributes: { name: 'Study area in MGA metres' } }] }), 0, 230),
      clip: at(node('clip'), 330, 110) },
    edges: [edge('roads.out', 'clip.candidate'), edge('area.out', 'clip.clipper')],
    act: async () => { await page.waitForSelector('[data-testid="node-clip"].has-error', { timeout: 30000 }); await page.waitForTimeout(800) } },
  { name: 'guide/agent', title: 'Untitled workflow', region: 'full', noRun: true, tab: 'none', nodes: {},
    act: async () => {
      await page.click('[data-testid="tab-map"]')
      await page.fill('[data-testid="chat-input"]', 'Count the fatal crashes inside each Victorian SA2, then map them.')
      await page.click('[data-testid="chat-send"]')
      await page.waitForSelector('[data-testid="turn-done"]', { timeout: 360000 })
      await page.waitForSelector('[data-testid="map-ramp"]', { timeout: 120000 })
      await page.waitForTimeout(4000)
    } },
]

// ---------------------------------------------------------------- page helpers
async function load(shot) {
  await page.evaluate(([doc]) => window.__geocanvas.store.replaceDocument({ schema_version: 1, id: crypto.randomUUID(), ...doc }, 0, 'Docs'),
    [{ name: shot.title, nodes: shot.nodes, edges: shot.edges ?? [] }])
  await page.waitForTimeout(1200)  // the canvas fits the new workflow into view
}

async function run(shot) {
  await page.click('[data-testid="run-button"]')
  const edges = (shot.edges ?? []).length
  await page.waitForFunction(() => !document.querySelector('[data-testid="run-button"]')?.textContent?.includes('Running'), null, { timeout: 120000 })
  if (edges) await page.waitForFunction((n) => document.querySelectorAll('[data-testid="edge-count"]').length >= n, edges, { timeout: 60000 })
  await page.waitForTimeout(600)
}

// Fits the workflow into the part of the canvas the parameters panel leaves free: zoom out until it
// fits, then drag the empty background to centre it there.
async function frame() {
  for (let i = 0; i < 5; i++) {
    const g = await page.evaluate(() => {
      const rs = [...document.querySelectorAll('.react-flow__node')].map((n) => n.getBoundingClientRect())
      const c = document.querySelector('[data-testid="canvas"]').getBoundingClientRect()
      const p = document.querySelector('[data-testid="node-panel"]')?.getBoundingClientRect()
      const area = { left: c.left + 50, right: (p ? p.left : c.right) - 40, top: c.top + 60, bottom: c.bottom - 40 }
      const box = { left: Math.min(...rs.map((r) => r.left)), right: Math.max(...rs.map((r) => r.right)), top: Math.min(...rs.map((r) => r.top)), bottom: Math.max(...rs.map((r) => r.bottom)) }
      // an empty spot of background to drag from
      let grab = null
      for (let y = c.top + 70; y < c.bottom - 20 && !grab; y += 37)
        for (let x = c.left + 70; x < area.right && !grab; x += 41)
          if (document.elementFromPoint(x, y)?.classList.contains('react-flow__pane')) grab = { x, y }
      return { area, box, grab }
    })
    if (!Number.isFinite(g.box.left)) return
    const fits = g.box.right - g.box.left <= g.area.right - g.area.left && g.box.bottom - g.box.top <= g.area.bottom - g.area.top
    if (!fits) { await page.click('.react-flow__controls-zoomout'); await page.waitForTimeout(400); continue }
    const dx = (g.area.left + g.area.right) / 2 - (g.box.left + g.box.right) / 2
    const dy = (g.area.top + g.area.bottom) / 2 - (g.box.top + g.box.bottom) / 2
    if (g.grab && (Math.abs(dx) > 4 || Math.abs(dy) > 4)) {
      await page.mouse.move(g.grab.x, g.grab.y)
      await page.mouse.down()
      await page.mouse.move(g.grab.x + dx, g.grab.y + dy, { steps: 12 })
      await page.mouse.up()
      await page.waitForTimeout(300)
    }
    return
  }
}

const portOf = (id, label) => page.locator(`[data-testid="node-${id}"] .gc-port.out`, { hasText: label }).first()

async function show(shot) {
  if (shot.focus) await page.click(`[data-testid="node-${shot.focus}"] .gc-node-title`)
  await page.waitForTimeout(500)
  await frame()
  if (shot.port) await portOf(shot.focus, shot.port).click()
  if (shot.inspect) await portOf(...shot.inspect).click()
  // the panel opens on the transformer's description; scroll to its settings, which the page explains
  await page.evaluate(() => document.querySelector('[data-testid="node-panel"] .np-section')?.scrollIntoView({ block: 'start' }))
  const tab = shot.tab ?? 'map'
  if (tab === 'none') return
  await page.click(`[data-testid="tab-${tab}"]`)  // the inspector keeps the last tab between shots
  if (tab === 'map') {
    await page.waitForSelector("[data-testid=map]:not([data-feature-count='0'])[data-feature-count]", { timeout: 90000 })
    if (shot.colorBy) {
      await page.selectOption('[data-testid="color-by"]', shot.colorBy)
      await page.waitForSelector('[data-testid="map-ramp"]', { timeout: 15000 })
    }
    await page.waitForTimeout(3500)  // basemap tiles
  } else {
    await page.waitForSelector(`[data-testid="${tab}"]`, { timeout: 60000 })
    await page.waitForTimeout(800)
  }
}

async function redact() {
  await page.evaluate((catalog) => {
    const who = document.querySelector('.identity b')
    if (who) who.textContent = 'you@example.com'
    if (catalog === 'main') return
    const swap = (t) => t.replaceAll(`${catalog}.`, 'main.').replaceAll(`\`${catalog}\``, '`main`')
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
    for (let n = walk.nextNode(); n; n = walk.nextNode()) if (n.nodeValue.includes(catalog)) n.nodeValue = swap(n.nodeValue)
    for (const el of document.querySelectorAll('input, textarea')) if (el.value.includes(catalog)) el.value = swap(el.value)
  }, catalog)
}

// Numbered callouts drawn over the page, for the guide's tour of the screen.
async function annotate(marks) {
  await page.evaluate((marks) => {
    const layer = document.createElement('div')
    layer.id = 'docs-marks'
    layer.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:99999'
    for (const m of marks) {
      const r = document.querySelector(m.sel)?.getBoundingClientRect()
      if (!r) continue
      const b = document.createElement('div')
      b.textContent = String(m.n)
      b.style.cssText = `position:absolute;left:${r.left + m.dx}px;top:${r.top + m.dy}px;width:34px;height:34px;border-radius:50%;background:#FF3621;color:#fff;font:700 18px/30px Inter,system-ui,sans-serif;text-align:center;border:2px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,.35)`
      layer.appendChild(b)
    }
    document.body.appendChild(layer)
  }, marks)
}

async function capture(name, region = 'work') {
  const clip = await page.evaluate((region) => {
    const box = (sel) => document.querySelector(sel)?.getBoundingClientRect()
    const parts = { work: ['[data-testid="canvas"]', '[data-testid="inspector"]'], canvas: ['[data-testid="canvas"]'], inspector: ['[data-testid="inspector"]'] }[region]
    if (!parts) return { x: 0, y: 0, width: innerWidth, height: innerHeight }
    const rs = parts.map(box)
    const x = Math.min(...rs.map((r) => r.left)), y = Math.min(...rs.map((r) => r.top))
    return { x, y, width: Math.max(...rs.map((r) => r.right)) - x, height: Math.max(...rs.map((r) => r.bottom)) - y }
  }, region)
  const png = join(tmp, `${name.replaceAll('/', '__')}.png`)
  await page.screenshot({ path: png, clip })
  const target = join(outDir, `${name}.${webp ? 'webp' : 'png'}`)
  mkdirSync(dirname(target), { recursive: true })
  if (webp) execFileSync('cwebp', ['-quiet', '-q', '86', png, '-o', target])
  else copyFileSync(png, target)
  return target
}

// ---------------------------------------------------------------- run
let failed = 0
for (const shot of SHOTS) {
  if (only && !only.some((o) => shot.name.endsWith(o))) continue
  try {
    await page.evaluate(() => { document.getElementById('docs-marks')?.remove(); window.__geocanvas.store.select?.(null) })
    await load(shot)
    if (!shot.noRun) await run(shot)
    if (shot.prepare) await shot.prepare()
    await show(shot)
    if (shot.act) await shot.act()
    await redact()
    if (shot.marks) await annotate(shot.marks)
    log(`saved ${await capture(shot.name, shot.region)}`)
  } catch (e) {
    failed++
    await page.screenshot({ path: join(tmp, `FAILED-${shot.name.replaceAll('/', '__')}.png`) })
    log(`FAIL ${shot.name}: ${String(e.message ?? e).split('\n')[0]}`)
  }
}
await browser.close()
console.log(failed ? `\n${failed} shot(s) failed; screenshots of the failures are in ${tmp}` : `\nAll shots saved to ${outDir}`)
if (!failed) rmSync(tmp, { recursive: true, force: true })
process.exit(failed ? 1 : 0)
