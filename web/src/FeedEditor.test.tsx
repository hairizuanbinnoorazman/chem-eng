import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react'
import {afterEach, describe, expect, it, vi} from 'vitest'

import FeedEditor from './FeedEditor'
import type {FeedEvaluation} from './types'

const components = [
  {id: 'water', name: 'Water', formula: 'H2O'},
  {id: 'ethanol', name: 'Ethanol', formula: 'C2H6O'},
]
const parameters = {state: {
  molar_flow: {value: 10, unit: 'mol/s'},
  mole_fractions: {water: 0.5, ethanol: 0.5},
  temperature: {value: 78, unit: 'degC'},
  pressure: {value: 70, unit: 'kPa'},
  phase: 'liquid',
}}

afterEach(cleanup)

const evaluate = vi.fn(async (state: Record<string, unknown>) => {
  const fractions = state.mole_fractions as Record<string, number>
  const total = Object.values(fractions).reduce((sum, value) => sum + value, 0)
  if (Math.abs(total - 1) > 1e-10) throw new Error(`Mole fractions must total 1. Current total: ${total}.`)
  return {
    valid: true as const,
    phase: 'liquid' as const,
    vapor_fraction: 0,
    molar_enthalpy: {value: 100, unit: 'J/mol'},
    description: 'Stable liquid.',
    method: 'Test equilibrium model',
    state: {...state, phase: 'liquid', vapor_fraction: 0, molar_enthalpy: {value: 100, unit: 'J/mol'}} as FeedEvaluation['state'],
  }
})

describe('FeedEditor', () => {
  it('edits common feed conditions without JSON', async () => {
    const onApply = vi.fn()
    render(<FeedEditor components={components} parameters={parameters} onApply={onApply} evaluate={evaluate} />)

    fireEvent.change(screen.getByLabelText('Molar flow'), {target: {value: '25'}})
    fireEvent.change(screen.getByLabelText('Temperature'), {target: {value: '85'}})
    fireEvent.change(screen.getByLabelText('Water mole fraction'), {target: {value: '0.25'}})
    fireEvent.change(screen.getByLabelText('Ethanol mole fraction'), {target: {value: '0.75'}})
    await waitFor(() => expect(screen.getByRole('button', {name: 'Apply feed conditions'}).hasAttribute('disabled')).toBe(false))
    fireEvent.click(screen.getByRole('button', {name: 'Apply feed conditions'}))

    expect(onApply).toHaveBeenCalledWith({state: {
      molar_flow: {value: 25, unit: 'mol/s'},
      mole_fractions: {water: 0.25, ethanol: 0.75},
      temperature: {value: 85, unit: 'degC'},
      pressure: {value: 70, unit: 'kPa'},
      phase: 'liquid',
      vapor_fraction: 0,
      molar_enthalpy: {value: 100, unit: 'J/mol'},
    }, phase_mode: 'auto'})
  })

  it('blocks invalid totals and can normalize composition', async () => {
    const onApply = vi.fn()
    render(<FeedEditor components={components} parameters={parameters} onApply={onApply} evaluate={evaluate} />)
    fireEvent.change(screen.getByLabelText('Water mole fraction'), {target: {value: '1'}})
    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('must total 1'))
    expect(screen.getByRole('button', {name: 'Apply feed conditions'}).hasAttribute('disabled')).toBe(true)
    expect(onApply).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', {name: 'Normalize composition'}))
    await waitFor(() => expect(screen.getByRole('button', {name: 'Apply feed conditions'}).hasAttribute('disabled')).toBe(false))
    fireEvent.click(screen.getByRole('button', {name: 'Apply feed conditions'}))
    expect(onApply).toHaveBeenCalled()
  })
})
