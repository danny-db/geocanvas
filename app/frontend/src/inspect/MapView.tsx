// The preview on a MapLibre basemap. One GeoJSON source; fill, outline, line and circle layers
// filtered by geometry type. Feature ids are row indexes, which is how the map and table share a pick.
import maplibregl, { type ExpressionSpecification, type GeoJSONSource } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useEffect, useRef, useState } from 'react'
import type { PreviewResult } from '../types'
import type { Pick } from './Inspector'
import { formatCell } from './TableView'

declare global { interface Window { __geocanvas_map?: maplibregl.Map } }

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
// Used when the basemap cannot load (offline, a blocked tile server): the data still draws.
const BLANK_STYLE: maplibregl.StyleSpecification = {
  version: 8, sources: {}, layers: [{ id: 'gc-background', type: 'background', paint: { 'background-color': '#eef1f2' } }],
}
const SOURCE = 'gc-preview'
const LAYERS = ['gc-fill', 'gc-outline', 'gc-line', 'gc-point']
const PICKED: ExpressionSpecification = ['boolean', ['feature-state', 'picked'], false]
const isType = (...types: string[]): ExpressionSpecification => ['match', ['geometry-type'], types, true, false]

type Bbox = [number, number, number, number]

// Sequential ramp (dataviz reference palette, blue 100/250/400/550/700): light means near zero.
const RAMP = ['#cde2fb', '#86b6ef', '#3987e5', '#1c5cab', '#0d366b']
const NO_VALUE = '#d7dadc'
const NUMERIC = /^(int|integer|bigint|long|smallint|tinyint|short|byte|double|float|real|decimal)/i

/** Quantile stops for an attribute's values in the preview; null when it has no numbers. */
export function shadeStops(features: GeoJSON.Feature[], attribute: string): { stops: [number, string][]; min: number; max: number } | null {
  const vals = features.map((f) => f.properties?.[attribute]).filter((v): v is number => typeof v === 'number' && Number.isFinite(v)).sort((a, b) => a - b)
  if (!vals.length) return null
  const q = (p: number) => vals[Math.min(vals.length - 1, Math.floor(p * (vals.length - 1)))]
  const stops: [number, string][] = []
  ;[0, 0.25, 0.5, 0.75, 1].forEach((p, i) => {
    const v = q(p)
    if (!stops.length || v > stops[stops.length - 1][0]) stops.push([v, RAMP[i]])
  })
  return { stops, min: vals[0], max: vals[vals.length - 1] }
}

function shadeExpr(attribute: string, stops: [number, string][]): ExpressionSpecification {
  const value: ExpressionSpecification = ['get', attribute]
  const ramp: ExpressionSpecification = stops.length === 1
    ? (RAMP[2] as unknown as ExpressionSpecification)
    : (['interpolate', ['linear'], value, ...stops.flat()] as unknown as ExpressionSpecification)
  return ['case', ['==', ['typeof', value], 'number'], ramp, NO_VALUE] as unknown as ExpressionSpecification
}

const cssVar = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#2272b4'

function addLayers(map: maplibregl.Map) {
  map.addSource(SOURCE, { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
  map.addLayer({ id: 'gc-fill', type: 'fill', source: SOURCE, filter: isType('Polygon', 'MultiPolygon'),
    paint: { 'fill-opacity': ['case', PICKED, 0.5, 0.18] } })
  map.addLayer({ id: 'gc-outline', type: 'line', source: SOURCE, filter: isType('Polygon', 'MultiPolygon'),
    paint: { 'line-width': ['case', PICKED, 2.5, 1.1] } })
  map.addLayer({ id: 'gc-line', type: 'line', source: SOURCE, filter: isType('LineString', 'MultiLineString'),
    layout: { 'line-cap': 'round', 'line-join': 'round' }, paint: { 'line-width': ['case', PICKED, 4.5, 2] } })
  map.addLayer({ id: 'gc-point', type: 'circle', source: SOURCE, filter: isType('Point', 'MultiPoint'),
    paint: { 'circle-radius': ['case', PICKED, 7, 4.5], 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.2 } })
}

function paint(map: maplibregl.Map, color: string, shade: { attribute: string; stops: [number, string][] } | null) {
  const ink = cssVar('--ink')
  if (shade) {
    const fill = shadeExpr(shade.attribute, shade.stops)
    map.setPaintProperty('gc-fill', 'fill-color', fill)
    map.setPaintProperty('gc-fill', 'fill-opacity', ['case', PICKED, 0.95, 0.82])
    // thin surface-coloured edges separate adjacent areas
    map.setPaintProperty('gc-outline', 'line-color', ['case', PICKED, ink, '#ffffff'])
    map.setPaintProperty('gc-outline', 'line-width', ['case', PICKED, 2.5, 0.7])
    map.setPaintProperty('gc-line', 'line-color', ['case', PICKED, ink, fill])
    map.setPaintProperty('gc-point', 'circle-color', fill)
    map.setPaintProperty('gc-point', 'circle-stroke-color', ['case', PICKED, ink, '#fff'])
    return
  }
  const edge: ExpressionSpecification = ['case', PICKED, ink, color]
  map.setPaintProperty('gc-fill', 'fill-color', color)
  map.setPaintProperty('gc-fill', 'fill-opacity', ['case', PICKED, 0.5, 0.18])
  map.setPaintProperty('gc-outline', 'line-color', edge)
  map.setPaintProperty('gc-outline', 'line-width', ['case', PICKED, 2.5, 1.1])
  map.setPaintProperty('gc-line', 'line-color', edge)
  map.setPaintProperty('gc-point', 'circle-color', color)
  map.setPaintProperty('gc-point', 'circle-stroke-color', ['case', PICKED, ink, '#fff'])
}

function geometryBounds(g: GeoJSON.Geometry | null): Bbox | null {
  if (!g) return null
  const b: Bbox = [Infinity, Infinity, -Infinity, -Infinity]
  const walk = (c: unknown): void => {
    if (!Array.isArray(c)) return
    if (typeof c[0] === 'number') {
      b[0] = Math.min(b[0], c[0]); b[1] = Math.min(b[1], c[1]); b[2] = Math.max(b[2], c[0]); b[3] = Math.max(b[3], c[1])
    } else c.forEach(walk)
  }
  const parts = g.type === 'GeometryCollection' ? g.geometries : [g]
  parts.forEach((p) => 'coordinates' in p && walk(p.coordinates))
  return Number.isFinite(b[0]) ? b : null
}

/** Built from DOM nodes and textContent: property names and values are untrusted data. */
function popupContent(props: GeoJSON.GeoJsonProperties): HTMLElement {
  const table = document.createElement('table')
  table.className = 'gi-popup'
  for (const [k, v] of Object.entries(props ?? {})) {
    const row = table.insertRow()
    const th = document.createElement('th')
    th.textContent = k
    row.appendChild(th)
    row.insertCell().textContent = formatCell(v)
  }
  if (!table.rows.length) table.insertRow().insertCell().textContent = 'No attributes'
  return table
}

export function MapView({ preview, colorVar, pick, onPick, colorBy, onColorBy }: {
  preview: PreviewResult
  colorVar: string
  pick: Pick | null
  onPick: (p: Pick | null) => void
  colorBy: string | null
  onColorBy: (attribute: string | null) => void
}) {
  const box = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const popup = useRef<maplibregl.Popup | null>(null)
  const picked = useRef<number | null>(null)
  const latest = useRef({ preview, onPick })
  const [ready, setReady] = useState(false)
  const [shown, setShown] = useState(0)
  useEffect(() => { latest.current = { preview, onPick } })

  const fc = preview.features as unknown as GeoJSON.FeatureCollection
  // Attributes that are numeric in type and in the data (big H3 ids arrive as strings).
  const numeric = preview.columns.filter((c) => NUMERIC.test(c.type ?? '') && fc.features.some((f) => typeof f.properties?.[c.name] === 'number')).map((c) => c.name)
  const shading = colorBy && numeric.includes(colorBy) ? shadeStops(fc.features, colorBy) : null

  const showPopup = (map: maplibregl.Map, at: maplibregl.LngLatLike, row: number) => {
    popup.current?.remove()
    const props = (latest.current.preview.features as unknown as GeoJSON.FeatureCollection).features[row]?.properties
    popup.current = new maplibregl.Popup({ closeButton: true, maxWidth: '320px', className: 'gi-popup-wrap' })
      .setLngLat(at).setDOMContent(popupContent(props)).addTo(map)
  }

  useEffect(() => {
    const map = new maplibregl.Map({
      container: box.current!, style: STYLE, center: [144.96, -37.81], zoom: 9,
      attributionControl: { compact: false }, dragRotate: false, pitchWithRotate: false,
    })
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    let fellBack = false
    const fallBack = () => {
      if (fellBack || map.loaded()) return
      fellBack = true
      console.warn('GeoCanvas: basemap unavailable, drawing data on a plain background')
      map.setStyle(BLANK_STYLE)
    }
    const basemapTimer = setTimeout(fallBack, 8000)
    map.on('error', () => { if (!map.isStyleLoaded()) fallBack() })
    map.on('load', () => { clearTimeout(basemapTimer); addLayers(map); setReady(true) })
    map.on('click', (e) => {
      const hit = map.getLayer('gc-fill') ? map.queryRenderedFeatures(e.point, { layers: LAYERS })[0] : undefined
      if (hit?.id === undefined) { popup.current?.remove(); latest.current.onPick(null); return }
      latest.current.onPick({ row: Number(hit.id), from: 'map' })
      showPopup(map, e.lngLat, Number(hit.id))
    })
    for (const layer of LAYERS) {
      map.on('mouseenter', layer, () => { map.getCanvas().style.cursor = 'pointer' })
      map.on('mouseleave', layer, () => { map.getCanvas().style.cursor = '' })
    }
    // the Table tab hides the map without unmounting it, and the inspector can change height
    const resize = new ResizeObserver(() => map.resize())
    resize.observe(box.current!)
    mapRef.current = map
    window.__geocanvas_map = map
    return () => {
      clearTimeout(basemapTimer)
      resize.disconnect()
      map.remove()
      mapRef.current = null
      picked.current = null
      if (window.__geocanvas_map === map) delete window.__geocanvas_map
      setReady(false)
    }
  }, [])

  const shadeKey = shading ? `${colorBy}:${shading.stops.map((x) => x[0]).join(',')}` : ''
  useEffect(() => {
    if (ready) paint(mapRef.current!, cssVar(colorVar), shading && colorBy ? { attribute: colorBy, stops: shading.stops } : null)
  }, [ready, colorVar, shadeKey])  // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    popup.current?.remove()
    picked.current = null
    ;(map.getSource(SOURCE) as GeoJSONSource).setData(fc)
    setShown(fc.features.length)
    const bbox = preview.geometry?.bbox
    if (bbox) map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 36, maxZoom: 15, duration: 500 })
  }, [ready, fc, preview.geometry])

  useEffect(() => {
    const map = mapRef.current
    if (!ready || !map) return
    if (picked.current !== null) map.setFeatureState({ source: SOURCE, id: picked.current }, { picked: false })
    picked.current = pick?.row ?? null
    if (!pick) return
    map.setFeatureState({ source: SOURCE, id: pick.row }, { picked: true })
    if (pick.from !== 'table') return
    const b = geometryBounds(fc.features[pick.row]?.geometry ?? null)
    if (!b) return
    map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: 60, maxZoom: 16, duration: 500 })
    showPopup(map, [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], pick.row)
  }, [ready, pick, fc])

  const types = Object.entries(preview.geometry?.types ?? {})
  return (
    <div className="gi-map" data-testid="map" data-feature-count={shown}>
      <div ref={box} className="gi-map-canvas" />
      {!preview.geometry && <div className="gi-map-note">This port has no geometry. Its attributes are in the Table tab.</div>}
      {types.length > 0 && (
        <div className="gi-legend" data-testid="map-legend">
          {shading && colorBy ? (
            <span className="gi-ramp" title={`Quantile shading of ${colorBy}`} data-testid="map-ramp">
              <b>{colorBy}</b>
              <span className="gi-ramp-num">{formatCell(shading.min)}</span>
              <span className="gi-ramp-bar" style={{ background: `linear-gradient(90deg, ${RAMP.join(', ')})` }} />
              <span className="gi-ramp-num">{formatCell(shading.max)}</span>
            </span>
          ) : (
            <>
              <i style={{ background: `var(${colorVar})` }} />
              {types.map(([t, n]) => `${n.toLocaleString()} ${t.replace(/^ST_/, '').toLowerCase()}${n === 1 ? '' : 's'}`).join(' · ')}
              {(preview.geometry?.null_or_empty ?? 0) > 0 && <span className="gi-legend-warn"> · {preview.geometry!.null_or_empty} without geometry</span>}
            </>
          )}
          {numeric.length > 0 && (
            <select className="gi-colorby" value={shading ? colorBy ?? '' : ''} onChange={(e) => onColorBy(e.target.value || null)} aria-label="Colour by" data-testid="color-by">
              <option value="">Colour by…</option>
              {numeric.map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          )}
        </div>
      )}
    </div>
  )
}
