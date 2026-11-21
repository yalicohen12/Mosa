import { Button } from '@/components/ui/button'
import type { ScenarioWeights } from '../api/types'
import { fmtUsd } from '../format'
import { DEFAULT_WEIGHTS, isDefaultWeights, setWeight, WEIGHT_KEYS } from '../scenarioWeights'
import { IntInput } from './IntInput'

const NAME = { bear: 'Bear', base: 'Base', bull: 'Bull' } as const

/** Editor for the bear / base / bull probabilities (#88). Changing one rescales the other two so the three always add
 *  to 100%; the result is shown as the probability-weighted value of the three scenarios. */
export function ScenarioWeightsEditor({ weights, values, onChange }: { weights: ScenarioWeights; values: Record<keyof ScenarioWeights, number>; onChange: (w: ScenarioWeights) => void }) {
  return (
    <div className="flex flex-col gap-2 text-[.9rem]">
      <p className="m-0">Bear, base and bull values weighted by how likely you think each scenario is. Changing one rescales the other two so they add to 100%.</p>
      <div className="grid grid-cols-[auto_4.5rem_auto] items-center gap-x-2 gap-y-1.5">
        {WEIGHT_KEYS.map((k) => (
          <div key={k} className="contents">
            <span>{NAME[k]} <span className="text-muted-foreground">{fmtUsd(values[k], 0)}</span></span>
            <IntInput className="h-8 text-right tabular-nums" value={Math.round(weights[k] * 100)} min={0} max={100} label={`${NAME[k]} scenario weight, percent`} onCommit={(n) => onChange(setWeight(weights, k, n / 100))} />
            <span aria-hidden="true">%</span>
          </div>
        ))}
      </div>
      {!isDefaultWeights(weights) && <Button variant="link" size="sm" className="self-start px-0" onClick={() => onChange(DEFAULT_WEIGHTS)}>Reset to 25 / 50 / 25</Button>}
    </div>
  )
}
