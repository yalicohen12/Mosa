import type { ScenarioName } from './store'

/**
 * The one headline value (#11). Mosa's value is the intrinsic value of the inputs on screen (DCF, or residual income
 * for financials); the verdict, margin of safety, header, Summary, chart line and gauge all read this number.
 * Other numbers are named for what they are, never "value" on their own: scenario chips (bear / base / bull defaults),
 * the scenario-weighted figure, the Relative tab's "DCF + multiples mix" and the Monte Carlo median.
 */
export type ValueModel = 'fcff' | 'ri'

const NAMES: Record<ScenarioName, readonly [label: string, inSentence: string]> = {
  base: ['Mosa value', "Mosa's value"],
  bear: ['Bear-case value', 'the bear-case value'],
  bull: ['Bull-case value', 'the bull-case value'],
  custom: ['Your value', 'your value'],
}

/** Label for the headline number: "Mosa value" for the default inputs, "Your value" once edited. */
export const valueName = (s: ScenarioName): string => NAMES[s][0]
/** The same name inside a sentence ("the price is 20% above Mosa's value of $X"). */
export const valueWho = (s: ScenarioName): string => NAMES[s][1]

export const MODEL_NAME: Record<ValueModel, string> = { fcff: 'DCF', ri: 'Residual income' }

export interface ValueRange { low: number; high: number }
/** Bear-to-bull range around the headline value; widened so the value itself always sits inside it. */
export function valueRange(sv: { bear: number; bull: number }, value?: number | null): ValueRange {
  const v = value != null && Number.isFinite(value) ? value : null
  return { low: v == null ? sv.bear : Math.min(sv.bear, v), high: v == null ? sv.bull : Math.max(sv.bull, v) }
}
