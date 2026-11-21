import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { ScenarioWeightsEditor } from './components/ScenarioWeights'
import { mcKey, mixWeights } from './mc'
import { DEFAULT_WEIGHTS, isDefaultWeights, setWeight, useScenarioWeights, weightedValue } from './scenarioWeights'

afterEach(cleanup)
beforeEach(() => useScenarioWeights.setState({ byTicker: {} }))

describe('scenario weights (#88)', () => {
  it('setting one weight rescales the other two in proportion and keeps the sum at 100%', () => {
    expect(setWeight(DEFAULT_WEIGHTS, 'bear', 0.4)).toEqual({ bear: 0.4, base: 0.4, bull: 0.2 })
    expect(setWeight({ bear: 0, base: 1, bull: 0 }, 'base', 0.5)).toEqual({ bear: 0.25, base: 0.5, bull: 0.25 })
    const w = setWeight(DEFAULT_WEIGHTS, 'bull', 0.333)
    expect(Math.round((w.bear + w.base + w.bull) * 100)).toBe(100)
    expect(setWeight(DEFAULT_WEIGHTS, 'base', 1.4)).toEqual({ bear: 0, base: 1, bull: 0 }) // clamped
  })
  it('weighted value and the default check', () => {
    expect(weightedValue({ bear: 80, base: 100, bull: 140 }, DEFAULT_WEIGHTS)).toBe(105)
    expect(isDefaultWeights(DEFAULT_WEIGHTS)).toBe(true)
    expect(isDefaultWeights({ bear: 0.3, base: 0.5, bull: 0.2 })).toBe(false)
  })
  it('mix is part of the Monte Carlo key, and only the DCF model mixes', () => {
    expect(mixWeights(false, 'fcff', DEFAULT_WEIGHTS)).toBeNull()
    expect(mixWeights(true, 'ri', DEFAULT_WEIGHTS)).toBeNull()
    expect(mixWeights(true, 'fcff', undefined)).toEqual(DEFAULT_WEIGHTS)
    expect(mcKey(null, null, 1, 1)).toBe(mcKey(null, null, 1, 1, null))
    expect(mcKey(null, null, 1, 1, DEFAULT_WEIGHTS)).not.toBe(mcKey(null, null, 1, 1, { bear: 0.3, base: 0.5, bull: 0.2 }))
  })
  it('editor commits a typed percent and offers a reset', () => {
    let w = DEFAULT_WEIGHTS
    const view = () => render(<ScenarioWeightsEditor weights={w} values={{ bear: 80, base: 100, bull: 140 }} onChange={(n) => { w = n }} />)
    view()
    const bear = screen.getByRole('textbox', { name: 'Bear scenario weight, percent' })
    act(() => { fireEvent.change(bear, { target: { value: '40' } }); fireEvent.blur(bear) })
    expect(w).toEqual({ bear: 0.4, base: 0.4, bull: 0.2 })
    cleanup(); view()
    act(() => { fireEvent.click(screen.getByRole('button', { name: 'Reset to 25 / 50 / 25' })) })
    expect(w).toEqual(DEFAULT_WEIGHTS)
  })
})
