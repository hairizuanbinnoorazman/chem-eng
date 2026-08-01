import {describe, expect, it} from 'vitest'

import {buildSimulationReport} from './report'
import type {Project, SolveResult} from './types'

const project: Project = {
  schema_version: '1.0',
  name: 'Test <Plant>',
  components: [{id: 'water', name: 'Water', formula: 'H2O'}],
  flowsheet: {
    units: [
      {id: 'feed', type: 'source', parameters: {state: {flow: 10}}},
      {id: 'product', type: 'sink', parameters: {}},
    ],
    connections: [{id: 'feed_stream', source: {unit: 'feed', port: 'out'}, target: {unit: 'product', port: 'in'}}],
  },
}

const result: SolveResult = {
  status: 'solved',
  steady_state_reached: true,
  streams: {feed_stream: {molar_flow: {value: 10, unit: 'mol/s'}, mole_fractions: {water: 1}, temperature: {value: 298.15, unit: 'K'}, pressure: {value: 1e5, unit: 'Pa'}, phase: 'liquid'}},
  residuals: [], boundary_residuals: [], tolerance_policy: {}, warnings: [],
  execution_order: ['feed', 'product'],
  degrees_of_freedom: {flowsheet: 0, by_unit: {feed: 0, product: 0}},
  unit_calculations: {},
}

describe('interactive HTML report', () => {
  it('contains the plant, values, explanation, and steady-state evidence', () => {
    const html = buildSimulationReport(project, result, new Date('2026-08-01T00:00:00Z'))
    expect(html).toContain('STEADY STATE REACHED')
    expect(html).toContain('Values reached at steady state')
    expect(html).toContain('How the plant works')
    expect(html).toContain('feed_stream')
    expect(html).toContain('298.15 K')
    expect(html).toContain('Test &lt;Plant&gt;')
    expect(html).toContain("document.querySelectorAll('[data-panel]')")
  })

  it('refuses to report a non-converged result', () => {
    expect(() => buildSimulationReport(project, {...result, steady_state_reached: false}))
      .toThrow('only be generated after steady state')
  })
})
