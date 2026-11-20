import type { ScenarioName } from '../store'

const cap = (s: string) => s[0].toUpperCase() + s.slice(1)

/** Shows that the inputs differ from the chosen scenario, and lets a scenario click be undone instead of silently discarding edits. */
export function ScenarioStatus({ scenario, origin, canUndo, onUndo, onResetScenario }: {
  scenario: ScenarioName; origin: string; canUndo: boolean; onUndo: () => void; onResetScenario: () => void
}) {
  return (
    <div className="scenario-status" aria-live="polite">
      {scenario === 'custom' && <>
        <span className="badge modified">Modified from {cap(origin)}</span>
        <button type="button" className="link" onClick={onResetScenario}>Back to {cap(origin)}</button>
      </>}
      {canUndo && <>
        <span className="muted">Your edits were replaced.</span>
        <button type="button" className="link" onClick={onUndo}>Undo</button>
      </>}
    </div>
  )
}
