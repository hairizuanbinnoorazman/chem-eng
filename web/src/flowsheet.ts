import type {Connection, Project, UnitDefinition} from './types'

export const unitDefaults: Record<string, Record<string, unknown>> = {
  source: {state: {molar_flow: {value: 10, unit: 'mol/s'}, mole_fractions: {water: 1}, temperature: {value: 25, unit: 'degC'}, pressure: {value: 1, unit: 'bar'}, phase: 'liquid'}},
  sink: {},
  mixer: {inlet_count: 2},
  splitter: {outlet_count: 2, split_fractions: [0.5, 0.5]},
  heater: {outlet_temperature: {value: 75, unit: 'degC'}},
  pump: {outlet_pressure: {value: 5, unit: 'bar'}, efficiency: 0.8},
  valve: {outlet_pressure: {value: 1, unit: 'bar'}},
  flash: {outlet_pressure: {value: 70, unit: 'kPa'}, outlet_temperature: {value: 78, unit: 'degC'}},
  cstr: {volume: {value: 1, unit: 'm3'}, rate_constant: {value: 0.001, unit: '1/s'}, reactant: 'ethanol', stoichiometry: {ethanol: -1, acetone: 1}, heat_of_reaction: {value: -50, unit: 'kJ/mol'}},
  pfr: {volume: {value: 1, unit: 'm3'}, rate_constant: {value: 0.001, unit: '1/s'}, reactant: 'ethanol', stoichiometry: {ethanol: -1, acetone: 1}, heat_of_reaction: {value: -50, unit: 'kJ/mol'}},
}

function positivePortCount(value: unknown, fallback: number): number {
  const count = Number(value ?? fallback)
  return Number.isInteger(count) && count > 0 ? count : fallback
}

export function inletPorts(unit: UnitDefinition): string[] {
  if (unit.type === 'source') return []
  if (unit.type === 'mixer') {
    const count = positivePortCount(unit.parameters.inlet_count, 2)
    return Array.from({length: count}, (_, index) => `in_${index + 1}`)
  }
  return ['in']
}

export function outletPorts(unit: UnitDefinition): string[] {
  if (unit.type === 'sink') return []
  if (unit.type === 'splitter') {
    const count = positivePortCount(unit.parameters.outlet_count, 2)
    return Array.from({length: count}, (_, index) => `out_${index + 1}`)
  }
  if (unit.type === 'flash') return ['vapor', 'liquid']
  return ['out']
}

export function connectUnits(
  project: Project,
  sourceId: string,
  targetId: string,
  sourcePort?: string | null,
  targetPort?: string | null,
): Project {
  const source = project.flowsheet.units.find((unit) => unit.id === sourceId)
  const target = project.flowsheet.units.find((unit) => unit.id === targetId)
  if (!source || !target) throw new Error('Both ends of a stream must reference an existing unit.')
  if (sourceId === targetId) throw new Error('A unit cannot connect directly to itself.')
  const downstream = new Map<string, string[]>()
  for (const connection of project.flowsheet.connections) {
    downstream.set(connection.source.unit, [
      ...(downstream.get(connection.source.unit) ?? []),
      connection.target.unit,
    ])
  }
  const pending = [targetId]
  const visited = new Set<string>()
  while (pending.length > 0) {
    const unitId = pending.pop()!
    if (unitId === sourceId) {
      throw new Error('That stream would create a recycle loop, which is not supported yet.')
    }
    if (visited.has(unitId)) continue
    visited.add(unitId)
    pending.push(...(downstream.get(unitId) ?? []))
  }

  const validSourcePorts = outletPorts(source)
  const validTargetPorts = inletPorts(target)
  const resolvedSourcePort = sourcePort ?? validSourcePorts[0]
  const resolvedTargetPort = targetPort ?? validTargetPorts[0]

  if (!resolvedSourcePort || !validSourcePorts.includes(resolvedSourcePort)) {
    throw new Error(`${sourceId} does not have outlet port “${resolvedSourcePort ?? ''}”.`)
  }
  if (!resolvedTargetPort || !validTargetPorts.includes(resolvedTargetPort)) {
    throw new Error(`${targetId} does not have inlet port “${resolvedTargetPort ?? ''}”.`)
  }

  const sourceOccupied = project.flowsheet.connections.some(
    (item) => item.source.unit === sourceId && item.source.port === resolvedSourcePort,
  )
  if (sourceOccupied) {
    throw new Error(`${sourceId}.${resolvedSourcePort} is already connected.`)
  }
  const targetOccupied = project.flowsheet.connections.some(
    (item) => item.target.unit === targetId && item.target.port === resolvedTargetPort,
  )
  if (targetOccupied) {
    throw new Error(`${targetId}.${resolvedTargetPort} is already connected.`)
  }

  const connection: Connection = {
    id: `${sourceId}_to_${targetId}_${project.flowsheet.connections.length + 1}`,
    source: {unit: sourceId, port: resolvedSourcePort},
    target: {unit: targetId, port: resolvedTargetPort},
  }
  return {
    ...project,
    flowsheet: {...project.flowsheet, connections: [...project.flowsheet.connections, connection]},
  }
}

export function emptyProject(): Project {
  return {
    schema_version: '1.0',
    name: 'Untitled process',
    components: [{id: 'water', name: 'Water', formula: 'H2O'}],
    flowsheet: {units: [], connections: []},
  }
}
