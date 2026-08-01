import {useEffect, useMemo, useState} from 'react'

import type {Component, FeedEvaluation, Quantity} from './types'

type FeedEditorProps = {
  components: Component[]
  parameters: Record<string, unknown>
  onApply: (parameters: Record<string, unknown>) => void
  evaluate: (state: Record<string, unknown>) => Promise<FeedEvaluation>
  onValidationChange?: (blocked: boolean) => void
}

type FeedDraft = {
  flowValue: string
  flowUnit: string
  temperatureValue: string
  temperatureUnit: string
  pressureValue: string
  pressureUnit: string
  fractions: Record<string, string>
}

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown>
    : {}
}

function quantity(value: unknown, fallbackValue: number, fallbackUnit: string): Quantity {
  const item = record(value)
  return {
    value: typeof item.value === 'number' ? item.value : fallbackValue,
    unit: typeof item.unit === 'string' ? item.unit : fallbackUnit,
  }
}

function draftFor(parameters: Record<string, unknown>, components: Component[]): FeedDraft {
  const state = record(parameters.state)
  const flow = quantity(state.molar_flow, 10, 'mol/s')
  const temperature = quantity(state.temperature, 25, 'degC')
  const pressure = quantity(state.pressure, 1, 'bar')
  const fractions = record(state.mole_fractions)
  return {
    flowValue: String(flow.value),
    flowUnit: flow.unit,
    temperatureValue: state.temperature === undefined ? '' : String(temperature.value),
    temperatureUnit: temperature.unit,
    pressureValue: state.pressure === undefined ? '' : String(pressure.value),
    pressureUnit: pressure.unit,
    fractions: Object.fromEntries(components.map((component, index) => [
      component.id,
      String(typeof fractions[component.id] === 'number' ? fractions[component.id] : index === 0 ? 1 : 0),
    ])),
  }
}

function optionalQuantity(value: string, unit: string): Quantity | undefined {
  if (value.trim() === '') return undefined
  return {value: Number(value), unit}
}

function draftNumber(value: string): number | null {
  if (value.trim() === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function stateFor(draft: FeedDraft, components: Component[]): Record<string, unknown> {
  return {
    molar_flow: {value: draftNumber(draft.flowValue), unit: draft.flowUnit},
    mole_fractions: Object.fromEntries(
      components.map((component) => [component.id, draftNumber(draft.fractions[component.id] ?? '')]),
    ),
    temperature: optionalQuantity(draft.temperatureValue, draft.temperatureUnit),
    pressure: optionalQuantity(draft.pressureValue, draft.pressureUnit),
  }
}

function physicalError(error: unknown): string {
  if (!(error instanceof Error)) return String(error)
  const contextual = error as Error & {context?: Record<string, unknown>}
  const range = contextual.context?.valid_range
  if (Array.isArray(range) && range.length === 2) {
    return `${error.message} Supported range: ${Number(range[0]).toFixed(2)}–${Number(range[1]).toFixed(2)} K.`
  }
  const component = contextual.context?.component_id
  return component ? `${error.message} Component: ${component}.` : error.message
}

export default function FeedEditor({components, parameters, onApply, evaluate, onValidationChange}: FeedEditorProps) {
  const [draft, setDraft] = useState(() => draftFor(parameters, components))
  const [error, setError] = useState<string | null>(null)
  const [evaluation, setEvaluation] = useState<FeedEvaluation | null>(null)
  const [checking, setChecking] = useState(false)

  useEffect(() => {
    setDraft(draftFor(parameters, components))
    setError(null)
    setEvaluation(null)
  }, [parameters, components])

  useEffect(() => {
    const state = stateFor(draft, components)
    let current = true
    setChecking(true)
    setEvaluation(null)
    setError(null)
    const timer = window.setTimeout(() => {
      void evaluate(state).then((result) => {
        if (!current) return
        setEvaluation(result)
        setChecking(false)
      }).catch((caught: unknown) => {
        if (!current) return
        setError(physicalError(caught))
        setChecking(false)
      })
    }, 200)
    return () => {
      current = false
      window.clearTimeout(timer)
    }
  }, [components, draft, evaluate])

  useEffect(() => {
    onValidationChange?.(checking || !evaluation || Boolean(error))
  }, [checking, error, evaluation, onValidationChange])

  useEffect(() => () => onValidationChange?.(false), [onValidationChange])

  const compositionTotal = useMemo(
    () => Object.values(draft.fractions).reduce((total, value) => total + (Number(value) || 0), 0),
    [draft.fractions],
  )

  function setField<K extends keyof FeedDraft>(field: K, value: FeedDraft[K]) {
    setDraft((current) => ({...current, [field]: value}))
  }

  function normalizeComposition() {
    const entries = Object.entries(draft.fractions).map(([id, value]) => [id, Number(value)] as const)
    const total = entries.reduce((sum, [, value]) => sum + (Number.isFinite(value) && value >= 0 ? value : 0), 0)
    if (total <= 0) {
      return
    }
    setField('fractions', Object.fromEntries(entries.map(([id, value]) => [
      id,
      String((Number.isFinite(value) && value >= 0 ? value : 0) / total),
    ])))
    setError(null)
  }

  function apply() {
    if (!evaluation) return
    onApply({...parameters, phase_mode: 'auto', state: evaluation.state})
    setError(null)
  }

  return (
    <div className="feed-editor">
      <div className="feed-form-grid">
        <label>
          <span>Molar flow</span>
          <div className="quantity-input">
            <input aria-label="Molar flow" type="number" min="0" step="any" value={draft.flowValue} onChange={(event) => setField('flowValue', event.target.value)} />
            <select aria-label="Molar flow unit" value={draft.flowUnit} onChange={(event) => setField('flowUnit', event.target.value)}>
              {['mol/s', 'mol/min', 'kmol/s', 'kmol/h'].map((unit) => <option key={unit}>{unit}</option>)}
            </select>
          </div>
        </label>
        <label>
          <span>Temperature</span>
          <div className="quantity-input">
            <input aria-label="Temperature" type="number" step="any" placeholder="Optional" value={draft.temperatureValue} onChange={(event) => setField('temperatureValue', event.target.value)} />
            <select aria-label="Temperature unit" value={draft.temperatureUnit} onChange={(event) => setField('temperatureUnit', event.target.value)}>
              {['degC', 'K'].map((unit) => <option key={unit}>{unit}</option>)}
            </select>
          </div>
        </label>
        <label>
          <span>Pressure</span>
          <div className="quantity-input">
            <input aria-label="Pressure" type="number" min="0" step="any" placeholder="Optional" value={draft.pressureValue} onChange={(event) => setField('pressureValue', event.target.value)} />
            <select aria-label="Pressure unit" value={draft.pressureUnit} onChange={(event) => setField('pressureUnit', event.target.value)}>
              {['Pa', 'kPa', 'bar', 'atm'].map((unit) => <option key={unit}>{unit}</option>)}
            </select>
          </div>
        </label>
      </div>

      <fieldset>
        <legend>Feed composition · mole fractions</legend>
        {components.map((component) => (
          <label className="composition-row" key={component.id}>
            <span>{component.name}<small>{component.formula ?? component.id}</small></span>
            <input aria-label={`${component.name} mole fraction`} type="number" min="0" max="1" step="any" value={draft.fractions[component.id] ?? '0'} onChange={(event) => setField('fractions', {...draft.fractions, [component.id]: event.target.value})} />
          </label>
        ))}
        <div className={`composition-total ${Math.abs(compositionTotal - 1) <= 1e-10 ? 'total-valid' : 'total-invalid'}`}>
          <span>Total</span><strong>{compositionTotal.toPrecision(8)}</strong>
        </div>
        <button type="button" onClick={normalizeComposition}>Normalize composition</button>
      </fieldset>

      <div className={`phase-evaluation ${error ? 'phase-invalid' : evaluation ? 'phase-valid' : ''}`} aria-live="polite">
        {checking && <><strong>Checking physical feasibility…</strong><span>Recalculating phase equilibrium</span></>}
        {!checking && evaluation && <><strong>Automatic phase: {evaluation.phase}</strong><span>{evaluation.description} Vapor fraction: {evaluation.vapor_fraction.toFixed(4)}.</span><small>{evaluation.method}</small></>}
        {!checking && error && <><strong>Configuration not possible</strong><span role="alert">{error}</span></>}
      </div>
      <button type="button" className="primary apply-feed" disabled={checking || !evaluation} onClick={apply}>Apply feed conditions</button>
    </div>
  )
}
