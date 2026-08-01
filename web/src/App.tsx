import {useCallback, useEffect, useMemo, useState} from 'react'
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  applyEdgeChanges,
  applyNodeChanges,
  type Connection as FlowConnection,
  type Edge,
  type EdgeChange,
  type NodeChange,
  type NodeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'

import {api} from './api'
import FeedEditor from './FeedEditor'
import {connectUnits, emptyProject, inletPorts, outletPorts, unitDefaults} from './flowsheet'
import {downloadSimulationReport} from './report'
import type {Project, ProjectSummary, SolveResult, UnitDefinition} from './types'
import UnitNode, {type UnitFlowNode} from './UnitNode'

const unitTypes = ['source', 'mixer', 'splitter', 'heater', 'pump', 'valve', 'cstr', 'pfr', 'flash', 'sink']
const equations: Record<string, string[]> = {
  source: ['State variables are boundary specifications.'],
  mixer: ['ṅout zi = Σ ṅk xk,i', 'Σ ṅk hk = ṅout hout (adiabatic)'],
  splitter: ['ṅj = fj ṅin', 'Σ fj = 1'],
  heater: ['Q̇ = ṅ (hout − hin)'],
  pump: ['Ẇ = ṅ V̄ ΔP / η'],
  valve: ['hout = hin'],
  flash: ['zi = β yi + (1−β) xi', 'yi = Ki xi', 'Σ zi(Ki−1)/(1+β(Ki−1)) = 0'],
  cstr: ['τ = V / v̇', 'X = kτ / (1 + kτ)  (first order)'],
  pfr: ['τ = V / v̇', 'X = 1 − exp(−kτ)  (first order)'],
  sink: ['Product boundary; no constitutive equation.'],
}

type FlowNode = UnitFlowNode
const nodeTypes: NodeTypes = {unit: UnitNode}

function nodesFor(project: Project): FlowNode[] {
  const depths = new Map(project.flowsheet.units.map((unit) => [unit.id, 0]))
  for (let pass = 0; pass < project.flowsheet.units.length; pass += 1) {
    for (const connection of project.flowsheet.connections) {
      const sourceDepth = depths.get(connection.source.unit) ?? 0
      const targetDepth = depths.get(connection.target.unit) ?? 0
      depths.set(connection.target.unit, Math.max(targetDepth, sourceDepth + 1))
    }
  }
  const columns = new Map<number, UnitDefinition[]>()
  for (const unit of project.flowsheet.units) {
    const depth = depths.get(unit.id) ?? 0
    columns.set(depth, [...(columns.get(depth) ?? []), unit])
  }

  return project.flowsheet.units.map((unit) => {
    const depth = depths.get(unit.id) ?? 0
    const column = columns.get(depth) ?? [unit]
    const row = column.findIndex((item) => item.id === unit.id)
    const connectedInlets = project.flowsheet.connections
      .filter((connection) => connection.target.unit === unit.id)
      .map((connection) => connection.target.port)
    const connectedOutlets = project.flowsheet.connections
      .filter((connection) => connection.source.unit === unit.id)
      .map((connection) => connection.source.port)
    return {
      id: unit.id,
      type: 'unit',
      position: {
        x: 70 + depth * 270,
        y: 240 + (row - (column.length - 1) / 2) * 180,
      },
      data: {
        label: unit.id,
        unitType: unit.type,
        inletPorts: inletPorts(unit),
        outletPorts: outletPorts(unit),
        connectedInlets,
        connectedOutlets,
      },
    }
  })
}

function edgesFor(project: Project): Edge[] {
  return project.flowsheet.connections.map((connection) => ({
    id: connection.id,
    source: connection.source.unit,
    sourceHandle: connection.source.port,
    target: connection.target.unit,
    targetHandle: connection.target.port,
    label: `${connection.source.port} → ${connection.target.port}`,
    animated: true,
  }))
}

export default function App() {
  const [project, setProject] = useState<Project>(emptyProject())
  const [projectId, setProjectId] = useState<string | null>(null)
  const [projects, setProjects] = useState<ProjectSummary[]>([])
  const [examples, setExamples] = useState<Array<{id: string; name: string}>>([])
  const [nodes, setNodes] = useState<FlowNode[]>([])
  const [edges, setEdges] = useState<Edge[]>([])
  const [selectedUnitId, setSelectedUnitId] = useState<string | null>(null)
  const [parameterDraft, setParameterDraft] = useState('{}')
  const [result, setResult] = useState<SolveResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [needsRerun, setNeedsRerun] = useState(true)
  const [hasSolved, setHasSolved] = useState(false)
  const [feedEditorBlocked, setFeedEditorBlocked] = useState(false)
  const [tutorialStep, setTutorialStep] = useState<number | null>(null)

  const selectedUnit = useMemo(
    () => project.flowsheet.units.find((unit) => unit.id === selectedUnitId) ?? null,
    [project, selectedUnitId],
  )

  const syncCanvas = useCallback((next: Project) => {
    setProject(next)
    setNodes(nodesFor(next))
    setEdges(edgesFor(next))
    setResult(null)
    setNeedsRerun(true)
    setError(null)
  }, [])

  const refreshProjects = useCallback(async () => {
    setProjects(await api.projects())
  }, [])

  useEffect(() => {
    Promise.all([api.examples(), api.projects()])
      .then(async ([exampleItems, projectItems]) => {
        setExamples(exampleItems)
        setProjects(projectItems)
        const preferred = exampleItems.find((item) => item.id === 'ethanol_water_flash') ?? exampleItems[0]
        const initialProject = preferred ? await api.example(preferred.id) : emptyProject()
        syncCanvas(initialProject)
        if (new URLSearchParams(window.location.search).get('autorun') === 'true') {
          setResult(await api.solve(initialProject))
          setNeedsRerun(false)
          setHasSolved(true)
        }
      })
      .catch((caught: Error) => setError(caught.message))
  }, [syncCanvas])

  useEffect(() => {
    setParameterDraft(JSON.stringify(selectedUnit?.parameters ?? {}, null, 2))
  }, [selectedUnit])

  const onNodesChange = useCallback(
    (changes: NodeChange<FlowNode>[]) => setNodes((current) => applyNodeChanges(changes, current)),
    [],
  )

  const onEdgesChange = useCallback(
    (changes: EdgeChange[]) => setEdges((current) => applyEdgeChanges(changes, current)),
    [],
  )

  const onConnect = useCallback((connection: FlowConnection) => {
    if (!connection.source || !connection.target) return
    try {
      const next = connectUnits(
        project,
        connection.source,
        connection.target,
        connection.sourceHandle,
        connection.targetHandle,
      )
      setProject(next)
      setNodes((current) => {
        const positions = new Map(current.map((node) => [node.id, node.position]))
        return nodesFor(next).map((node) => ({
          ...node,
          position: positions.get(node.id) ?? node.position,
        }))
      })
      setEdges(edgesFor(next))
      setResult(null)
      setNeedsRerun(true)
      setError(null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught))
    }
  }, [project])

  const onEdgesDelete = useCallback((deletedEdges: Edge[]) => {
    const deletedIds = new Set(deletedEdges.map((edge) => edge.id))
    const next = {
      ...project,
      flowsheet: {
        ...project.flowsheet,
        connections: project.flowsheet.connections.filter(
          (connection) => !deletedIds.has(connection.id),
        ),
      },
    }
    setProject(next)
    setNodes((current) => {
      const positions = new Map(current.map((node) => [node.id, node.position]))
      return nodesFor(next).map((node) => ({
        ...node,
        position: positions.get(node.id) ?? node.position,
      }))
    })
    setEdges(edgesFor(next))
    setResult(null)
    setNeedsRerun(true)
    setError(null)
  }, [project])

  async function perform(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught))
    } finally {
      setBusy(false)
    }
  }

  function addUnit(type: string) {
    const index = project.flowsheet.units.filter((unit) => unit.type === type).length + 1
    const unit: UnitDefinition = {
      id: `${type}_${index}`,
      type,
      parameters: structuredClone(unitDefaults[type] ?? {}),
    }
    const next: Project = {
      ...project,
      flowsheet: {...project.flowsheet, units: [...project.flowsheet.units, unit]},
    }
    syncCanvas(next)
    setSelectedUnitId(unit.id)
  }

  function updateParameters() {
    if (!selectedUnit) return
    try {
      const parameters = JSON.parse(parameterDraft) as Record<string, unknown>
      const next = {
        ...project,
        flowsheet: {
          ...project.flowsheet,
          units: project.flowsheet.units.map((unit) =>
            unit.id === selectedUnit.id ? {...unit, parameters} : unit,
          ),
        },
      }
      setProject(next)
      setResult(null)
      setNeedsRerun(true)
      setError(null)
    } catch {
      setError('Unit parameters must be valid JSON.')
    }
  }

  function applySelectedUnitParameters(parameters: Record<string, unknown>) {
    if (!selectedUnit) return
    const next = {
      ...project,
      flowsheet: {
        ...project.flowsheet,
        units: project.flowsheet.units.map((unit) =>
          unit.id === selectedUnit.id ? {...unit, parameters} : unit,
        ),
      },
    }
    setProject(next)
    setParameterDraft(JSON.stringify(parameters, null, 2))
    setResult(null)
    setNeedsRerun(true)
    setError(null)
  }

  const evaluateFeed = useCallback(
    (state: Record<string, unknown>) => api.evaluateFeed(project.components, state),
    [project.components],
  )

  async function runSimulation() {
    const solved = await api.solve(project)
    setResult(solved)
    setNeedsRerun(false)
    setHasSolved(true)
  }

  const setFeedValidation = useCallback((blocked: boolean) => setFeedEditorBlocked(blocked), [])

  function removeSelectedUnit() {
    if (!selectedUnitId) return
    const next = {
      ...project,
      flowsheet: {
        units: project.flowsheet.units.filter((unit) => unit.id !== selectedUnitId),
        connections: project.flowsheet.connections.filter(
          (connection) => connection.source.unit !== selectedUnitId && connection.target.unit !== selectedUnitId,
        ),
      },
    }
    setSelectedUnitId(null)
    syncCanvas(next)
  }

  function exportProject() {
    const blob = new Blob([JSON.stringify(project, null, 2)], {type: 'application/json'})
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = `${project.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') || 'openplant'}.json`
    link.click()
    URL.revokeObjectURL(link.href)
  }

  async function importProject(file: File) {
    const imported = JSON.parse(await file.text()) as Project
    syncCanvas(imported)
    setProjectId(null)
  }

  const tutorial = [
    'Choose the ethanol-water flash example or start a blank project.',
    'Drag unit cards onto the canvas and connect source handles to target handles.',
    'Select each unit to inspect its parameters and governing equations.',
    'Run the model, then inspect stream states, residuals, warnings, and convergence.',
    'Save locally to SQLite or export the versioned JSON for coursework.',
  ]

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <span className="eyebrow">OPEN PROCESS LAB</span>
          <h1>OpenPlant</h1>
        </div>
        <label className="project-name">
          <span>Project</span>
          <input
            value={project.name}
            onChange={(event) => setProject({...project, name: event.target.value})}
            aria-label="Project name"
          />
        </label>
        <div className="top-actions">
          <button onClick={() => setTutorialStep(0)}>Tutorial</button>
          <button onClick={exportProject}>Export JSON</button>
          <label className="button-like">
            Import JSON
            <input
              type="file"
              accept="application/json"
              onChange={(event) => event.target.files?.[0] && void importProject(event.target.files[0])}
            />
          </label>
          <button
            className={`primary ${needsRerun && hasSolved ? 'rerun-needed' : ''}`}
            disabled={busy || feedEditorBlocked}
            title={feedEditorBlocked ? 'Resolve the invalid feed conditions before running.' : undefined}
            onClick={() => void perform(runSimulation)}
          >
            {busy ? 'Working…' : needsRerun && hasSolved ? 'Rerun simulation' : 'Run simulation'}
          </button>
        </div>
      </header>

      <aside className="left-panel" aria-label="Project and unit palette">
        <section>
          <div className="section-heading"><h2>Projects</h2><button onClick={() => {syncCanvas(emptyProject()); setProjectId(null)}}>New</button></div>
          <select
            aria-label="Saved project"
            value={projectId ?? ''}
            onChange={(event) => void perform(async () => {
              const stored = await api.project(event.target.value)
              setProjectId(stored.id)
              syncCanvas(stored.project)
            })}
          >
            <option value="">Saved projects</option>
            {projects.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
          </select>
          <div className="row-actions">
            <button onClick={() => void perform(async () => {
              const stored = projectId ? await api.update(projectId, project) : await api.create(project)
              setProjectId(stored.id)
              await refreshProjects()
            })}>Save</button>
          </div>
          <select
            aria-label="Tutorial example"
            defaultValue=""
            onChange={(event) => void perform(async () => {
              syncCanvas(await api.example(event.target.value))
              setProjectId(null)
            })}
          >
            <option value="" disabled>Load an example</option>
            {examples.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
          </select>
        </section>

        <section>
          <h2>Unit operations</h2>
          <p className="hint">Add units, then drag between node handles to connect them.</p>
          <div className="unit-palette">
            {unitTypes.map((type) => (
              <button key={type} onClick={() => addUnit(type)} className={`palette-${type}`}>
                <span>{type.slice(0, 2).toUpperCase()}</span>{type}
              </button>
            ))}
          </div>
        </section>

        <section>
          <h2>Components</h2>
          <ul className="component-list">
            {project.components.map((component) => (
              <li key={component.id}><span>{component.formula ?? '•'}</span>{component.name}</li>
            ))}
          </ul>
        </section>
      </aside>

      <main
        id="workspace"
        className="workspace"
        tabIndex={0}
        onKeyDown={(event) => {
          if ((event.key === 'Delete' || event.key === 'Backspace') && selectedUnitId) removeSelectedUnit()
        }}
        aria-label="Flowsheet editor. Press Delete to remove the selected unit."
      >
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onEdgesDelete={onEdgesDelete}
          onConnect={onConnect}
          onNodeClick={(_, node) => setSelectedUnitId(node.id)}
          fitView
          snapToGrid
          snapGrid={[20, 20]}
          aria-label="Interactive process flowsheet"
        >
          <Background gap={20} color="#b8c8c0" />
          <MiniMap pannable zoomable />
          <Controls />
        </ReactFlow>
        <div className="canvas-status">
          <span>{project.flowsheet.units.length} units</span>
          <span>{project.flowsheet.connections.length} streams</span>
          <span>Schema {project.schema_version}</span>
        </div>
      </main>

      <aside className="right-panel" aria-label="Inspector and results">
        {error && <div className="error-card" role="alert"><strong>Model issue</strong><p>{error}</p></div>}
        <section>
          <div className="section-heading">
            <h2>Inspector</h2>
            {selectedUnit && <button className="danger" onClick={removeSelectedUnit}>Delete</button>}
          </div>
          {selectedUnit ? (
            <>
              <dl className="unit-summary"><dt>ID</dt><dd>{selectedUnit.id}</dd><dt>Type</dt><dd>{selectedUnit.type}</dd></dl>
              {selectedUnit.type === 'source' ? (
                <>
                  <FeedEditor
                    components={project.components}
                    parameters={selectedUnit.parameters}
                    onApply={applySelectedUnitParameters}
                    evaluate={evaluateFeed}
                    onValidationChange={setFeedValidation}
                  />
                  <details className="advanced-parameters">
                    <summary>Advanced JSON parameters</summary>
                    <label className="field-label" htmlFor="parameters">Parameters (versioned JSON)</label>
                    <textarea id="parameters" value={parameterDraft} onChange={(event) => setParameterDraft(event.target.value)} />
                    <button onClick={updateParameters}>Apply JSON parameters</button>
                  </details>
                </>
              ) : (
                <>
                  <label className="field-label" htmlFor="parameters">Parameters (versioned JSON)</label>
                  <textarea id="parameters" value={parameterDraft} onChange={(event) => setParameterDraft(event.target.value)} />
                  <button onClick={updateParameters}>Apply parameters</button>
                </>
              )}
              <div className="equation-card">
                <h3>Governing equations</h3>
                {(equations[selectedUnit.type] ?? []).map((equation) => <code key={equation}>{equation}</code>)}
                {result?.unit_calculations[selectedUnit.id] && (
                  <pre>{JSON.stringify(result.unit_calculations[selectedUnit.id], null, 2)}</pre>
                )}
              </div>
            </>
          ) : <p className="empty-state">Select a unit to edit specifications and inspect its equations.</p>}
        </section>

        <section className="results-section">
          <h2>Results</h2>
          {!result ? <p className="empty-state">Run the simulation to inspect stream states and residuals.</p> : (
            <>
              <div className={`solve-status status-${result.status}`}>{result.status.replaceAll('_', ' ')}</div>
              {result.steady_state_reached && (
                <div className="steady-state-card">
                  <strong>Steady state reached</strong>
                  <p>All material and energy residuals are within tolerance.</p>
                  <button className="primary" onClick={() => downloadSimulationReport(project, result)}>
                    Download interactive HTML report
                  </button>
                </div>
              )}
              <h3>Streams</h3>
              <div className="table-scroll"><table><thead><tr><th>Stream</th><th>Flow mol/s</th><th>T K</th><th>P Pa</th><th>Phase</th></tr></thead><tbody>
                {Object.entries(result.streams).map(([id, state]) => <tr key={id}><td>{id}</td><td>{state.molar_flow.value.toPrecision(5)}</td><td>{state.temperature?.value.toFixed(2) ?? '—'}</td><td>{state.pressure?.value.toPrecision(5) ?? '—'}</td><td>{state.phase ?? '—'}</td></tr>)}
              </tbody></table></div>
              <h3>Overall flowsheet balances</h3>
              <div className="table-scroll"><table><thead><tr><th>Quantity</th><th>Normalized</th><th>Tolerance</th><th>Pass</th></tr></thead><tbody>
                {result.boundary_residuals.map((item, index) => <tr key={`${item.quantity}-${item.component_id}-${index}`}><td>{item.component_id ?? item.quantity}</td><td>{item.normalized_value.toExponential(2)}</td><td>{item.tolerance.relative.toExponential(1)}</td><td>{item.passed ? '✓' : '✕'}</td></tr>)}
              </tbody></table></div>
              <h3>Unit balances</h3>
              <div className="table-scroll"><table><thead><tr><th>Unit</th><th>Quantity</th><th>Normalized</th><th>Pass</th></tr></thead><tbody>
                {result.residuals.map((item, index) => <tr key={`${item.unit_id}-${item.quantity}-${index}`}><td>{item.unit_id}</td><td>{item.component_id ?? item.quantity}</td><td>{item.normalized_value.toExponential(2)}</td><td>{item.passed ? '✓' : '✕'}</td></tr>)}
              </tbody></table></div>
              {result.warnings.map((warning) => <div className="warning-card" key={warning.code}><strong>{warning.code}</strong><p>{warning.message}</p></div>)}
            </>
          )}
        </section>
      </aside>

      {tutorialStep !== null && (
        <div className="tutorial-backdrop" role="dialog" aria-modal="true" aria-labelledby="tutorial-title">
          <div className="tutorial-card">
            <span className="eyebrow">STEP {tutorialStep + 1} OF {tutorial.length}</span>
            <h2 id="tutorial-title">Build an inspectable flash process</h2>
            <p>{tutorial[tutorialStep]}</p>
            <div className="tutorial-actions">
              <button onClick={() => setTutorialStep(null)}>Close</button>
              <button className="primary" onClick={() => setTutorialStep(tutorialStep + 1 < tutorial.length ? tutorialStep + 1 : null)}>
                {tutorialStep + 1 < tutorial.length ? 'Next' : 'Finish'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
