import { useEffect } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { AnimatedNumber } from '../motion'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { dismissToast, notify } from '@/lib/notify'
import type { Origin } from '../urlstate'
import type { ScenarioName } from '../store'

const cap = (s: string) => s[0].toUpperCase() + s.slice(1)
const UNDO = 'scenario-undo'

/** Shows that the inputs differ from the chosen scenario, and turns a scenario click into an Undo toast instead of silently discarding edits. */
export function ScenarioStatus({ scenario, origin, canUndo, onUndo, onResetScenario }: {
  scenario: ScenarioName; origin: string; canUndo: boolean; onUndo: () => void; onResetScenario: () => void
}) {
  useEffect(() => {
    if (!canUndo) { void dismissToast(UNDO); return }
    // stays until used, dismissed or the next edit clears `prev` (the store drops the undo then)
    void notify('Your edits were replaced.', { id: UNDO, duration: Infinity, action: { label: 'Undo', onClick: onUndo } })
    return () => { void dismissToast(UNDO) }
  }, [canUndo, onUndo])
  if (scenario !== 'custom') return null
  return (
    <div className="col-span-full flex flex-wrap items-center gap-2">
      <Badge variant="warn">Modified from {cap(origin)}</Badge>
      <Button variant="link" onClick={onResetScenario}>Back to {cap(origin)}</Button>
    </div>
  )
}

const SCEN: [Origin, string][] = [['bear', 'Bear'], ['base', 'Base'], ['bull', 'Bull']]

/** Scenario switch with the value of each case (header). One-of-many, so a toggle group (radio semantics, arrow keys). */
export function ScenarioChips({ scenario, values, fmt, onPick }: { scenario: ScenarioName; values: Record<Origin, number>; fmt: (n: number) => string; onPick: (s: Origin) => void }) {
  return (
    <ToggleGroup type="single" variant="pill" aria-label="Scenario values" value={scenario} onValueChange={(v) => v && v !== 'custom' && onPick(v as Origin)} className="justify-end max-[1099px]:justify-start">
      {SCEN.map(([k, l]) => <ToggleGroupItem key={k} variant="pill" value={k}>{l} <strong><AnimatedNumber value={values[k]} format={fmt} /></strong></ToggleGroupItem>)}
    </ToggleGroup>
  )
}

/** Scenario switch in the assumptions panel; Custom is only available while the inputs differ from every preset. */
export function ScenarioPicker({ scenario, onPick, onReset }: { scenario: ScenarioName; onPick: (s: Origin) => void; onReset: () => void }) {
  return (
    <div className="my-2.5 flex flex-wrap items-center gap-1">
      <ToggleGroup type="single" variant="pill" aria-label="Scenario" value={scenario} onValueChange={(v) => v && v !== 'custom' && onPick(v as Origin)} className="gap-1">
        {SCEN.map(([k, l]) => <ToggleGroupItem key={k} variant="pill" value={k} className="rounded-md">{l}</ToggleGroupItem>)}
        <ToggleGroupItem variant="pill" value="custom" disabled={scenario !== 'custom'} className="rounded-md">Custom</ToggleGroupItem>
      </ToggleGroup>
      <Button variant="link" className="ml-auto" onClick={onReset}>Reset</Button>
    </div>
  )
}
