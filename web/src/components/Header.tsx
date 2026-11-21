import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/badge'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'
import type { Reliability } from '../api/types'
import type { Note } from '../dataQuality'
import { fmtSignedPct, fmtUsd, upsideClass } from '../format'
import type { ScenarioName } from '../store'
import type { Origin } from '../urlstate'
import { AnimatedNumber, SPRING } from '../motion'
import { Flash } from '../motion/Flash'
import { Sub } from './Bits'
import { METHOD } from '../methodAnchors'
import { HowLink } from './HowLink'
import { DataQualityBadge } from './Notes'
import { MODEL_NAME, valueName, type ValueModel } from '../mosaValue'
import { ScenarioChips, ScenarioStatus } from './ScenarioStatus'
import { ScenarioWeightsEditor } from './ScenarioWeights'
import { useWeights, weightedValue } from '../scenarioWeights'

interface Props {
  company: { ticker: string; name: string; sector: string | null; industry: string | null; as_of: string; price: number; reliability?: Reliability | null; scenario_values: Record<Origin | 'blended', number> }
  notes: Note[]
  /** which model the headline value comes from; the label itself is the canonical name (mosaValue.ts) */
  model: ValueModel
  value?: number
  upside?: number | null
  mos?: number | null
  tvBadge?: ReactNode
  /** The current inputs were rejected: the numbers are from the last valid inputs. */
  invalid?: boolean
  /** a first-frame estimate while a WACC / terminal-growth drag waits for the server (#69); shown with "≈" */
  estimate?: number | null
  store: { scenario: ScenarioName; origin: Origin; prev: unknown; undo: () => void; reset: () => void; applyScenario: (s: Origin) => void }
}

const Stat = ({ label, children }: { label: ReactNode; children: ReactNode }) => <div className="flex flex-col"><Sub>{label}</Sub>{children}</div>
const FlashStat = ({ label, value, children }: { label: ReactNode; value?: number | null; children: ReactNode }) => <Flash value={value} className="flex flex-col"><Sub>{label}</Sub>{children}</Flash>

/** Company header shared by both valuation models: identity, price, scenario switch, headline numbers. */
export function CompanyHeaderView({ company, notes, model, value, upside, mos, tvBadge, invalid, store, estimate }: Props) {
  const sv = company.scenario_values
  const nm = company.reliability?.level === 'unusable' // no colour that reads as a verdict
  const tone = (n: number | null | undefined) => (nm ? '' : upsideClass(n))
  const label = valueName(store.scenario)
  const [weights, setWeights] = useWeights(company.ticker)
  const est = estimate != null && !invalid
  return (
    <header id="verdict-anchor" className="grid grid-cols-[1fr_auto_auto] items-center gap-x-7 gap-y-3 rounded-[10px] border border-border bg-card px-[18px] py-3.5 max-[1099px]:grid-cols-1">
      <div>
        <h1 className="text-2xl font-semibold">{company.ticker} <span className="text-base font-normal text-muted-foreground">{company.name}</span></h1>
        <div className="mt-0.5 text-[.85rem] text-muted-foreground">{[company.sector, company.industry, `as of ${company.as_of}`].filter(Boolean).join(' · ')} <DataQualityBadge notes={notes} reliability={company.reliability} /></div>
      </div>
      <Stat label="Price"><strong className="text-[1.15rem] tabular-nums">{fmtUsd(company.price)}</strong></Stat>
      <div className="flex flex-wrap items-center justify-end gap-1.5 max-[1099px]:justify-start">
        <ScenarioChips scenario={store.scenario} values={sv} fmt={(n) => fmtUsd(n, 0)} onPick={store.applyScenario} />
        <Popover>
          <PopoverTrigger className="cursor-pointer rounded px-1.5 text-[.85rem] text-secondary-foreground underline decoration-dotted underline-offset-4 outline-ring focus-visible:outline-2">Scenario-weighted <strong><AnimatedNumber value={weightedValue(sv, weights)} format={(n) => fmtUsd(n, 0)} /></strong></PopoverTrigger>
          <PopoverContent><ScenarioWeightsEditor weights={weights} values={sv} onChange={setWeights} /></PopoverContent>
        </Popover>
      </div>
      <ScenarioStatus scenario={store.scenario} origin={store.origin} canUndo={!!store.prev} onUndo={store.undo} onResetScenario={store.reset} />
      <div className={cn('col-span-full flex flex-wrap items-center gap-x-[22px] gap-y-2 border-t border-border pt-2.5', invalid && '[&>:not([data-keep])]:opacity-50')}>
        {invalid && <Badge variant="warn" data-keep="">Last valid inputs</Badge>}
        <FlashStat label={<>{label} <span className="font-normal opacity-80">· {MODEL_NAME[model]}</span><HowLink to={model === 'ri' ? METHOD.ri : METHOD.dcf} what={`the ${label.toLowerCase()}`} /></>} value={value}><strong className="text-[1.7rem] tabular-nums">{est && <span aria-hidden="true">≈</span>}<AnimatedNumber value={est ? estimate : value} format={fmtUsd} spring={SPRING.track} /></strong></FlashStat>
        {est && <Badge data-keep="" title="Read off the sensitivity grid until the server's value arrives">Estimate<span className="sr-only"> from the sensitivity grid, confirming</span></Badge>}
        <Stat label="Upside"><strong className={cn('text-[1.15rem] tabular-nums', tone(upside))}><AnimatedNumber value={upside} format={fmtSignedPct} spring={SPRING.track} eps={5e-5} /></strong></Stat>
        <Stat label={<>Margin of safety<HowLink to={METHOD.verdict} what="the margin of safety" /></>}><strong className={cn('text-[1.15rem] tabular-nums', tone(mos))}><AnimatedNumber value={mos} format={fmtSignedPct} spring={SPRING.track} eps={5e-5} /></strong></Stat>
        {tvBadge && <Badge variant="warn">{tvBadge}</Badge>}
      </div>
    </header>
  )
}
