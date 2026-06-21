import {describe, expect, it} from 'vitest'
import {connectUnits, emptyProject, sourcePort, targetPort} from './flowsheet'
import type {UnitDefinition} from './types'

describe('flowsheet helpers', () => {
  it('maps special operation ports', () => {
    expect(sourcePort({id: 'f', type: 'flash', parameters: {}})).toBe('vapor')
    expect(sourcePort({id: 's', type: 'splitter', parameters: {}})).toBe('out_1')
  })

  it('assigns mixer inlets in order', () => {
    const mixer: UnitDefinition = {id: 'mix', type: 'mixer', parameters: {inlet_count: 2}}
    let project = emptyProject()
    project.flowsheet.units = [
      {id: 'a', type: 'source', parameters: {}},
      {id: 'b', type: 'source', parameters: {}},
      mixer,
    ]
    project = connectUnits(project, 'a', 'mix')
    expect(project.flowsheet.connections[0].target.port).toBe('in_1')
    expect(targetPort(mixer, project)).toBe('in_2')
  })
})
