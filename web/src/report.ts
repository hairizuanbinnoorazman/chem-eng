import type {MaterialState, Project, SolveResult} from './types'

const equations: Record<string, string> = {
  source: 'Boundary state specification',
  mixer: 'ṅout zi = Σ ṅk xk,i; Σ ṅk hk = ṅout hout (adiabatic)',
  splitter: 'ṅj = fj ṅin; Σ fj = 1',
  heater: 'Q̇ = ṅ (hout − hin)',
  pump: 'Ẇ = ṅ V̄ ΔP / η',
  valve: 'hout = hin (isenthalpic)',
  flash: 'zi = β yi + (1−β) xi; yi = Ki xi',
  cstr: 'τ = V / v̇; X = kτ / (1 + kτ)',
  pfr: 'τ = V / v̇; X = 1 − exp(−kτ)',
  sink: 'Product boundary',
}

function escapeHtml(value: unknown): string {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function format(value: number | undefined, digits = 5): string {
  if (value === undefined) return '—'
  if (value === 0) return '0'
  const magnitude = Math.abs(value)
  return magnitude >= 1e5 || magnitude < 1e-3
    ? value.toExponential(3)
    : value.toLocaleString('en', {maximumSignificantDigits: digits})
}

function quantity(state: MaterialState, key: 'molar_flow' | 'temperature' | 'pressure'): string {
  const item = state[key]
  return item ? `${format(item.value)} ${escapeHtml(item.unit)}` : '—'
}

function reportSvg(project: Project): string {
  const units = project.flowsheet.units
  const depths = new Map(units.map((unit) => [unit.id, 0]))
  for (let pass = 0; pass < units.length; pass += 1) {
    for (const connection of project.flowsheet.connections) {
      depths.set(
        connection.target.unit,
        Math.max(depths.get(connection.target.unit) ?? 0, (depths.get(connection.source.unit) ?? 0) + 1),
      )
    }
  }
  const columns = new Map<number, string[]>()
  for (const unit of units) {
    const depth = depths.get(unit.id) ?? 0
    columns.set(depth, [...(columns.get(depth) ?? []), unit.id])
  }
  const positions = new Map(units.map((unit) => {
    const depth = depths.get(unit.id) ?? 0
    const column = columns.get(depth) ?? [unit.id]
    return [unit.id, {x: depth * 220 + 30, y: column.indexOf(unit.id) * 110 + 35}] as const
  }))
  const width = Math.max(760, (Math.max(0, ...depths.values()) + 1) * 220 + 30)
  const height = Math.max(140, Math.max(1, ...Array.from(columns.values(), (items) => items.length)) * 110 + 30)
  const lines = project.flowsheet.connections.map((connection) => {
    const source = positions.get(connection.source.unit) ?? {x: 0, y: 0}
    const target = positions.get(connection.target.unit) ?? {x: 0, y: 0}
    const fromX = source.x + 140
    const fromY = source.y + 32
    const toX = target.x
    const toY = target.y + 32
    return `<g><line x1="${fromX}" y1="${fromY}" x2="${toX}" y2="${toY}" marker-end="url(#arrow)"/><text x="${(fromX + toX) / 2}" y="${(fromY + toY) / 2 - 7}">${escapeHtml(connection.id)}</text></g>`
  }).join('')
  const boxes = units.map((unit) => {
    const {x, y} = positions.get(unit.id) ?? {x: 0, y: 0}
    return `<g class="unit-svg"><rect x="${x}" y="${y}" width="140" height="64" rx="9"/><text x="${x + 70}" y="${y + 27}">${escapeHtml(unit.id)}</text><text class="kind" x="${x + 70}" y="${y + 47}">${escapeHtml(unit.type)}</text></g>`
  }).join('')
  return `<svg class="flowsheet" viewBox="0 0 ${width} ${height}" role="img" aria-label="Plant flowsheet"><defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z"/></marker></defs>${lines}${boxes}</svg>`
}

export function buildSimulationReport(
  project: Project,
  result: SolveResult,
  generatedAt = new Date(),
): string {
  if (!result.steady_state_reached) {
    throw new Error('A report can only be generated after steady state is reached.')
  }
  const streamRows = Object.entries(result.streams).map(([id, state]) => `
    <tr data-search="${escapeHtml(`${id} ${state.phase ?? ''} ${Object.keys(state.mole_fractions).join(' ')}`.toLowerCase())}">
      <td><strong>${escapeHtml(id)}</strong></td><td>${quantity(state, 'molar_flow')}</td>
      <td>${quantity(state, 'temperature')}</td><td>${quantity(state, 'pressure')}</td>
      <td>${escapeHtml(state.phase ?? '—')}</td><td>${format(state.vapor_fraction)}</td>
      <td>${Object.entries(state.mole_fractions).map(([component, fraction]) => `${escapeHtml(component)}: ${format(fraction)}`).join('<br>')}</td>
    </tr>`).join('')
  const unitCards = project.flowsheet.units.map((unit) => `
    <details class="unit-detail"><summary><span>${escapeHtml(unit.id)}</span><small>${escapeHtml(unit.type)}</small></summary>
      <p>${escapeHtml(equations[unit.type] ?? 'Unit-operation calculation')}</p>
      <div class="two-col"><div><h4>Specifications</h4><pre>${escapeHtml(JSON.stringify(unit.parameters, null, 2))}</pre></div>
      <div><h4>Calculated values</h4><pre>${escapeHtml(JSON.stringify(result.unit_calculations[unit.id] ?? {}, null, 2))}</pre></div></div>
    </details>`).join('')
  const balanceRows = [...result.boundary_residuals, ...result.residuals].map((item) => `
    <tr><td>${escapeHtml(item.unit_id)}</td><td>${escapeHtml(item.component_id ?? item.quantity)}</td>
    <td>${format(item.value)}</td><td>${format(item.normalized_value)}</td><td class="pass">${item.passed ? 'PASS' : 'FAIL'}</td></tr>`).join('')
  const warningHtml = result.warnings.length
    ? result.warnings.map((warning) => `<li><strong>${escapeHtml(warning.code)}</strong> — ${escapeHtml(warning.message)}</li>`).join('')
    : '<li>No solver or property warnings.</li>'

  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeHtml(project.name)} — steady-state report</title>
<style>
:root{font-family:Inter,system-ui,sans-serif;color:#17342b;background:#edf3ef;--green:#173f34;--mint:#b9e2d0;--line:#cbd8d1;--paper:#fff;--orange:#df7044}*{box-sizing:border-box}body{margin:0}header{background:var(--green);color:white;padding:2.4rem max(4vw,1.2rem)}header h1{margin:.35rem 0;font-size:clamp(1.8rem,4vw,3.2rem)}header p{margin:.25rem 0;color:#d5e9df}.badge{display:inline-block;background:var(--mint);color:#153b31;border-radius:999px;padding:.5rem .8rem;font-weight:800;letter-spacing:.06em}.tabs{position:sticky;top:0;z-index:3;display:flex;gap:.4rem;padding:.7rem max(4vw,1.2rem);background:#fff;border-bottom:1px solid var(--line)}button,input{font:inherit}button{border:0;border-radius:6px;padding:.65rem .9rem;background:#e7efea;cursor:pointer}button.active{background:var(--green);color:white}main{max-width:1400px;margin:auto;padding:2rem max(4vw,1.2rem)}.panel{display:none}.panel.active{display:block}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1rem}.metric,.card,details{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:1rem}.metric strong{display:block;font-size:1.65rem}.metric span,small{color:#60736b}.flowsheet{width:100%;min-width:720px;background:white;border:1px solid var(--line);border-radius:10px}.flowsheet line{stroke:#658379;stroke-width:2}.flowsheet marker path{fill:#658379}.flowsheet rect{fill:#f9fffb;stroke:#386457;stroke-width:2}.flowsheet text{text-anchor:middle;font-size:11px;font-weight:700}.flowsheet .kind{font-size:9px;fill:#64756e}.diagram-scroll{overflow-x:auto;margin:1rem 0}table{width:100%;border-collapse:collapse;background:white}th,td{text-align:left;border-bottom:1px solid var(--line);padding:.7rem;vertical-align:top}th{background:#e8f0eb;font-size:.75rem;text-transform:uppercase}.table-scroll{overflow:auto;border:1px solid var(--line);border-radius:9px}.filter{width:min(420px,100%);padding:.7rem;border:1px solid #9eb2a8;border-radius:6px;margin:0 0 1rem}.unit-detail{margin:.7rem 0}.unit-detail summary{display:flex;justify-content:space-between;cursor:pointer;font-weight:800}.two-col{display:grid;grid-template-columns:1fr 1fr;gap:1rem}pre{overflow:auto;background:#f2f6f3;padding:1rem;border-radius:6px;font-size:.78rem}.pass{font-weight:800;color:#187044}.warning{border-left:4px solid #d2a327}.print-only{display:none}@media(max-width:700px){.two-col{grid-template-columns:1fr}.tabs{overflow:auto}}@media print{.tabs{display:none}.panel{display:block!important;break-before:page}.panel:first-of-type{break-before:auto}.print-only{display:block}body{background:white}}
</style></head><body>
<header><span class="badge">STEADY STATE REACHED</span><h1>${escapeHtml(project.name)}</h1><p>Generated ${escapeHtml(generatedAt.toISOString())} · OpenPlant schema ${escapeHtml(project.schema_version)}</p><p>This report is self-contained and records the model specifications and calculated result at generation time.</p></header>
<nav class="tabs" aria-label="Report sections"><button class="active" data-panel="overview">Overview</button><button data-panel="streams">Stream values</button><button data-panel="units">How it works</button><button data-panel="quality">Balance checks</button><button onclick="window.print()">Print / PDF</button></nav>
<main>
<section id="overview" class="panel active"><h2>Plant setup</h2><div class="metrics"><div class="metric"><strong>${project.flowsheet.units.length}</strong><span>unit operations</span></div><div class="metric"><strong>${project.flowsheet.connections.length}</strong><span>material streams</span></div><div class="metric"><strong>${project.components.length}</strong><span>components</span></div><div class="metric"><strong>${result.execution_order.length}</strong><span>units executed</span></div></div><div class="diagram-scroll">${reportSvg(project)}</div><div class="card"><h3>Execution order</h3><p>${result.execution_order.map(escapeHtml).join(' → ')}</p><h3>Components</h3><p>${project.components.map((component) => `${escapeHtml(component.name)} (${escapeHtml(component.formula ?? component.id)})`).join(', ')}</p></div></section>
<section id="streams" class="panel"><h2>Values reached at steady state</h2><input id="stream-filter" class="filter" type="search" placeholder="Filter by stream, phase, or component…" aria-label="Filter streams"><div class="table-scroll"><table><thead><tr><th>Stream</th><th>Molar flow</th><th>Temperature</th><th>Pressure</th><th>Phase</th><th>Vapor fraction</th><th>Composition</th></tr></thead><tbody id="stream-rows">${streamRows}</tbody></table></div></section>
<section id="units" class="panel"><h2>How the plant works</h2><p>Open each unit to compare its input specifications with the calculated values produced by the steady-state solver.</p>${unitCards}</section>
<section id="quality" class="panel"><h2>Steady-state evidence</h2><div class="card"><p><strong>Criterion:</strong> zero unresolved degrees of freedom and every material/energy conservation residual within its scale-aware tolerance.</p><p>Flowsheet degrees of freedom: <strong>${result.degrees_of_freedom.flowsheet}</strong></p></div><h3>Warnings</h3><ul class="card warning">${warningHtml}</ul><h3>Residual checks</h3><div class="table-scroll"><table><thead><tr><th>Scope</th><th>Quantity</th><th>Raw residual</th><th>Normalized</th><th>Result</th></tr></thead><tbody>${balanceRows}</tbody></table></div></section>
</main><script>
document.querySelectorAll('[data-panel]').forEach(function(button){button.addEventListener('click',function(){document.querySelectorAll('[data-panel]').forEach(function(item){item.classList.remove('active')});document.querySelectorAll('.panel').forEach(function(panel){panel.classList.remove('active')});button.classList.add('active');document.getElementById(button.dataset.panel).classList.add('active')})});
document.getElementById('stream-filter').addEventListener('input',function(event){var query=event.target.value.toLowerCase();document.querySelectorAll('#stream-rows tr').forEach(function(row){row.hidden=!row.dataset.search.includes(query)})});
</script></body></html>`
}

export function downloadSimulationReport(project: Project, result: SolveResult): void {
  const html = buildSimulationReport(project, result)
  const blob = new Blob([html], {type: 'text/html;charset=utf-8'})
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = `${project.name.toLowerCase().replace(/[^a-z0-9]+/g, '-') || 'openplant'}-steady-state-report.html`
  link.click()
  URL.revokeObjectURL(link.href)
}
