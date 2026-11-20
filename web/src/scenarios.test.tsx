import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Assumptions, RIAssumptions, SavedScenario, ScenarioSet } from './api/types'

const store: SavedScenario[] = []
vi.mock('./api/client', async (orig) => {
  const m = await orig<typeof import('./api/client')>()
  return {
    ...m,
    listScenarios: async () => [...store],
    createScenario: async (ticker: string, name: string, assumptions: Assumptions | RIAssumptions) => {
      if (store.some((s) => s.name === name)) throw new m.ApiError(409, 'duplicate')
      const s: SavedScenario = { id: `id${store.length + 1}`, ticker, name, assumptions, created_at: '2026-11-21T10:00:00Z', updated_at: '2026-11-21T10:00:00Z' }
      store.unshift(s)
      return s
    },
    updateScenario: async (id: string, patch: { name?: string }) => {
      const s = store.find((x) => x.id === id)!
      Object.assign(s, patch)
      return { ...s }
    },
    deleteScenario: async (id: string) => { store.splice(store.findIndex((x) => x.id === id), 1) },
  }
})
vi.mock('./lib/notify', () => ({ notify: async () => undefined }))
const { SavedScenariosCard } = await import('./components/SavedScenarios')
const { useAssumptions } = await import('./store')

afterEach(() => { cleanup(); store.length = 0 })

const renderCard = (a: Assumptions | null, onLoad = vi.fn()) => {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SavedScenariosCard ticker="AAPL" assumptions={a} onLoad={onLoad} />
    </QueryClientProvider>,
  )
  return onLoad
}

describe('saved scenarios card', () => {
  it('saves under a trimmed name, shows a 409 inline, loads, renames and deletes', async () => {
    const a = { revenue_growth_y1: 0.1 } as Assumptions
    const onLoad = renderCard(a)
    expect(await screen.findByText(/No saved scenarios yet/)).toBeTruthy()
    const input = screen.getByLabelText('Scenario name')
    fireEvent.change(input, { target: { value: '  bull ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save current inputs' }))
    expect(await screen.findByText('bull')).toBeTruthy()

    fireEvent.change(input, { target: { value: 'bull' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save current inputs' }))
    expect((await screen.findByRole('alert')).textContent).toMatch(/already used/)

    fireEvent.click(screen.getByRole('button', { name: 'Load bull' }))
    expect(onLoad).toHaveBeenCalledWith(a)

    fireEvent.click(screen.getByRole('button', { name: 'Rename bull' }))
    fireEvent.change(screen.getByLabelText('New name for bull'), { target: { value: 'bull 2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Rename' }))
    expect(await screen.findByText('bull 2')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Delete bull 2' }))
    await waitFor(() => expect(screen.queryByText('bull 2')).toBeNull())
  })

  it('cannot save before assumptions are loaded or without a name', () => {
    renderCard(null)
    expect((screen.getByRole('button', { name: 'Save current inputs' }) as HTMLButtonElement).disabled).toBe(true)
  })
})

describe('store load', () => {
  it('loads a saved set as custom on Base, fills newer fields from Base, and is undoable', () => {
    const base = { revenue_growth_y1: 0.05, wacc_override: null, horizon_years: 5 } as unknown as Assumptions
    const defaults = { bear: base, base, bull: base } as unknown as ScenarioSet
    const s = useAssumptions.getState()
    s.init('ZZZ', defaults)
    useAssumptions.getState().set('revenue_growth_y1', 0.07)
    useAssumptions.getState().load({ revenue_growth_y1: 0.2 } as Assumptions)
    let st = useAssumptions.getState()
    expect(st.scenario).toBe('custom')
    expect(st.assumptions).toEqual({ ...base, revenue_growth_y1: 0.2 })
    useAssumptions.getState().undo()
    st = useAssumptions.getState()
    expect(st.assumptions?.revenue_growth_y1).toBe(0.07)
  })
})
