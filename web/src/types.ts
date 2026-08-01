export type Quantity = {value: number; unit: string}

export type Component = {
  id: string
  name: string
  formula?: string
  ideal_properties?: Record<string, unknown>
}

export type MaterialState = {
  molar_flow: Quantity
  mole_fractions: Record<string, number>
  temperature?: Quantity
  pressure?: Quantity
  phase?: string
  vapor_fraction?: number
  molar_enthalpy?: Quantity
}

export type UnitDefinition = {
  id: string
  type: string
  parameters: Record<string, unknown>
}

export type Connection = {
  id: string
  source: {unit: string; port: string}
  target: {unit: string; port: string}
}

export type Project = {
  schema_version: '1.0'
  name: string
  components: Component[]
  flowsheet: {units: UnitDefinition[]; connections: Connection[]}
}

export type ProjectSummary = {
  id: string
  name: string
  created_at: string
  updated_at: string
}

export type StoredProject = ProjectSummary & {project: Project}

export type FeedEvaluation = {
  valid: true
  phase: 'liquid' | 'vapor' | 'two-phase'
  vapor_fraction: number
  molar_enthalpy: Quantity
  description: string
  method: string
  state: MaterialState
}

export type ResidualTolerance = {absolute: number; relative: number}

export type Residual = {
  unit_id: string
  quantity: string
  component_id: string | null
  value: number
  normalized_value: number
  passed: boolean
  tolerance: ResidualTolerance
}

export type SolveResult = {
  status: string
  steady_state_reached: boolean
  streams: Record<string, MaterialState>
  residuals: Residual[]
  boundary_residuals: Residual[]
  tolerance_policy: Record<string, ResidualTolerance>
  warnings: Array<{code: string; message: string; context: Record<string, unknown>}>
  execution_order: string[]
  degrees_of_freedom: {flowsheet: number; by_unit: Record<string, number>}
  unit_calculations: Record<string, Record<string, unknown>>
}
