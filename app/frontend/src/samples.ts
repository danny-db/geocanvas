// Ready-made demo workflows on the Victorian demo layers (setup/01_demo_data.sql). Each takes the schema the
// layers live in: the app's write schema, from /api/me.
import type { Workflow } from './types'

export const SAMPLES: { title: string; blurb: string; workflow: (T: string) => Workflow }[] = [
  {
    title: 'Fatal crashes per SA2',
    blurb: 'Filter severe crashes, count them inside each Victorian SA2 and write the result.',
    workflow: (T) => ({
      schema_version: 1, id: crypto.randomUUID(), name: 'Fatal crashes per SA2',
      nodes: {
        crashes: { kind: 'read_table', params: { table: `${T}.vic_road_crashes` }, position: { x: 60, y: 60 } },
        fatal: { kind: 'test_condition', params: { condition: "severity = 'Fatal accident'" }, position: { x: 350, y: 60 } },
        sa2: { kind: 'read_table', params: { table: `${T}.vic_sa2` }, position: { x: 350, y: 260 } },
        per_sa2: { kind: 'spatial_join', params: { predicate: 'contains', mode: 'count' }, position: { x: 640, y: 160 } },
        write: { kind: 'write_table', params: { table: 'fatal_crashes_by_sa2' }, position: { x: 930, y: 160 } },
      },
      edges: [
        { from: 'crashes.out', to: 'fatal.in' },
        { from: 'sa2.out', to: 'per_sa2.left' },
        { from: 'fatal.passed', to: 'per_sa2.right' },
        { from: 'per_sa2.joined', to: 'write.in' },
      ],
    }),
  },
  {
    title: 'Crash hotspots on an H3 grid',
    blurb: 'Bin Melbourne crashes into resolution 9 hexagons and summarise each cell.',
    workflow: (T) => ({
      schema_version: 1, id: crypto.randomUUID(), name: 'Crash hotspots on an H3 grid',
      nodes: {
        crashes: { kind: 'read_table', params: { table: `${T}.vic_road_crashes`, filter: "lga_name = 'MELBOURNE'" }, position: { x: 60, y: 80 } },
        cells: { kind: 'h3_cells', params: { mode: 'point', resolution: 9, geometry: 'cell' }, position: { x: 350, y: 80 } },
        hotspots: { kind: 'summary_statistics', params: { group_by: ['h3_cell'], statistics: [{ statistic: 'count', output: 'crashes' }], geometry: 'union' }, position: { x: 640, y: 80 } },
      },
      edges: [{ from: 'crashes.out', to: 'cells.in' }, { from: 'cells.out', to: 'hotspots.in' }],
    }),
  },
  {
    title: 'Crashes within 30 m of arterial roads',
    blurb: 'Buffer the road network and keep the crashes that fall inside it.',
    workflow: (T) => ({
      schema_version: 1, id: crypto.randomUUID(), name: 'Crashes near roads',
      nodes: {
        roads: { kind: 'read_table', params: { table: `${T}.melbourne_roads` }, position: { x: 60, y: 60 } },
        corridor: { kind: 'buffer', params: { distance: '30 m', dissolve_all: true }, position: { x: 350, y: 60 } },
        crashes: { kind: 'read_table', params: { table: `${T}.vic_road_crashes`, filter: "lga_name = 'MELBOURNE'" }, position: { x: 350, y: 240 } },
        near: { kind: 'filter_by_location', params: { predicate: 'intersects' }, position: { x: 640, y: 150 } },
      },
      edges: [
        { from: 'roads.out', to: 'corridor.in' },
        { from: 'crashes.out', to: 'near.candidate' },
        { from: 'corridor.out', to: 'near.filter' },
      ],
    }),
  },
]
