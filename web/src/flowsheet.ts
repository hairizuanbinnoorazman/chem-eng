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
}

export function sourcePort(unit: UnitDefinition): string {
  if (unit.type === 'splitter') return 'out_1'
  if (unit.type === 'flash') return 'vapor'
  return 'out'
}

export function targetPort(unit: UnitDefinition, project: Project): string {
  if (unit.type !== 'mixer') return 'in'
  const occupied = new Set(
    project.flowsheet.connections
      .filter((item) => item.target.unit === unit.id)
      .map((item) => item.target.port),
  )
  const count = Number(unit.parameters.inlet_count ?? 2)
  for (let index = 1; index <= count; index += 1) {
    if (!occupied.has(`in_${index}`)) return `in_${index}`
  }
  return `in_${count}`
}

export function connectUnits(project: Project, sourceId: string, targetId: string): Project {
  const source = project.flowsheet.units.find((unit) => unit.id === sourceId)
  const target = project.flowsheet.units.find((unit) => unit.id === targetId)
  if (!source || !target) return project
  const connection: Connection = {
    id: `${sourceId}_to_${targetId}_${project.flowsheet.connections.length + 1}`,
    source: {unit: sourceId, port: sourcePort(source)},
    target: {unit: targetId, port: targetPort(target, project)},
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
