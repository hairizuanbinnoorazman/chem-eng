import {describe, expect, it} from 'vitest'
import {connectUnits, emptyProject, inletPorts, outletPorts} from './flowsheet'
import type {UnitDefinition} from './types'

describe('flowsheet helpers', () => {
  it('maps all operation ports', () => {
    expect(outletPorts({id: 'f', type: 'flash', parameters: {}})).toEqual(['vapor', 'liquid'])
    expect(outletPorts({id: 's', type: 'splitter', parameters: {outlet_count: 3}}))
      .toEqual(['out_1', 'out_2', 'out_3'])
    expect(inletPorts({id: 'm', type: 'mixer', parameters: {inlet_count: 3}}))
      .toEqual(['in_1', 'in_2', 'in_3'])
  })

  it('connects the exact selected handles', () => {
    const mixer: UnitDefinition = {id: 'mix', type: 'mixer', parameters: {inlet_count: 2}}
    let project = emptyProject()
    project.flowsheet.units = [
      {id: 'a', type: 'source', parameters: {}},
      {id: 'b', type: 'source', parameters: {}},
      mixer,
    ]
    project = connectUnits(project, 'a', 'mix', 'out', 'in_2')
    expect(project.flowsheet.connections[0].source.port).toBe('out')
    expect(project.flowsheet.connections[0].target.port).toBe('in_2')
  })

  it('connects both flash outlets and rejects occupied ports', () => {
    let project = emptyProject()
    project.flowsheet.units = [
      {id: 'flash', type: 'flash', parameters: {}},
      {id: 'vapor_product', type: 'sink', parameters: {}},
      {id: 'liquid_product', type: 'sink', parameters: {}},
    ]
    project = connectUnits(project, 'flash', 'vapor_product', 'vapor', 'in')
    project = connectUnits(project, 'flash', 'liquid_product', 'liquid', 'in')

    expect(project.flowsheet.connections.map((item) => item.source.port))
      .toEqual(['vapor', 'liquid'])
    expect(() => connectUnits(project, 'flash', 'vapor_product', 'vapor', 'in'))
      .toThrow('flash.vapor is already connected')
  })

  it('rejects self-connections and invalid handles', () => {
    const project = emptyProject()
    project.flowsheet.units = [
      {id: 'a', type: 'source', parameters: {}},
      {id: 'b', type: 'sink', parameters: {}},
    ]

    expect(() => connectUnits(project, 'a', 'a', 'out', 'in')).toThrow('directly to itself')
    expect(() => connectUnits(project, 'a', 'b', 'missing', 'in')).toThrow('does not have outlet')
  })

  it('rejects a connection that would introduce a recycle loop', () => {
    let project = emptyProject()
    project.flowsheet.units = [
      {id: 'a', type: 'heater', parameters: {}},
      {id: 'b', type: 'heater', parameters: {}},
    ]
    project = connectUnits(project, 'a', 'b', 'out', 'in')

    expect(() => connectUnits(project, 'b', 'a', 'out', 'in')).toThrow('recycle loop')
  })
})
