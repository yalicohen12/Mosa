import { memo, useMemo, useRef } from 'react'
import type { AnyReady } from '../api/types'
import { priceValueOption } from '../charts/options'
import { fmtUsd } from '../format'
import { useValueHistory } from '../hooks'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { chartHeight, ChartFrame } from './ChartFrame'
import { ValueBacktest } from './ValueBacktest'

const position = (p: number, bear: number, bull: number) =>
  p > bull ? 'the price is above even the bull case' : p < bear ? 'the price is below even the bear case' : 'the price sits inside the range'

/** Memoised: re-renders when the live value changes, not on every slider frame (#77). */
/** `label` is the headline value's canonical name (mosaValue.valueName): "Mosa value" or "Your value". */
export const PriceValueChart = memo(function PriceValueChart({ company, live, label = 'Mosa value' }: { company: AnyReady; live?: number; label?: string }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const height = chartHeight(compact)
  const sv = company.scenario_values
  const vh = useValueHistory(company.ticker).data
  const history = useMemo(() => (vh?.points.length ? vh.points.map((p) => ({ date: p.date, bear: p.bear, base: p.base, bull: p.bull })) : undefined), [vh])
  const option = useMemo(
    () => priceValueOption({ t, prices: company.price_history, sv, live, label, price: company.price, compact, height, history }),
    [t, sv, company.price_history, company.price, live, label, compact, height, history],
  )
  const ref = useEChart(option, undefined, box)
  // monthly closes (every 4th weekly point, newest first) keep the table readable; the chart has the weekly detail
  const table = useMemo(() => (vh?.points.length
    ? { caption: `${company.ticker} price against the value Mosa's default assumptions gave at each quarter-end`, head: ['Quarter-end', 'Price', 'Bear', 'Base', 'Bull'],
      rows: [...vh.points].reverse().map((p) => [p.date, fmtUsd(p.price), fmtUsd(p.bear, 0), fmtUsd(p.base, 0), fmtUsd(p.bull, 0)]) }
    : { caption: `${company.ticker} monthly closing price`, head: ['Week of', 'Close'],
      rows: company.price_history.filter((_, i, a) => (a.length - 1 - i) % 4 === 0).reverse().map(([d, c]) => [d, fmtUsd(c)]) }),
  [company.ticker, company.price_history, vh])
  return (
    <>
    <ChartFrame
      chartRef={ref} option={option} title="Price vs value" sub="5y weekly" height={height} status={company.price_history.length ? 'ready' : 'empty'}
      message="No price history for this ticker."
      aria={`Price history against bear ${fmtUsd(sv.bear, 0)}, base ${fmtUsd(sv.base, 0)} and bull ${fmtUsd(sv.bull, 0)} values for ${company.ticker}; current price ${fmtUsd(company.price)}${live != null ? `, ${label.toLowerCase()} ${fmtUsd(live, 0)}` : ''}`}
      summary={<>Price {fmtUsd(company.price, 0)} against a bear-to-bull range of {fmtUsd(sv.bear, 0)} to {fmtUsd(sv.bull, 0)}{live != null && <>; {label.toLowerCase()} {fmtUsd(live, 0)}</>}; {position(company.price, sv.bear, sv.bull)}.</>}
      table={table}
    >
      {history && <p className="mt-1.5 text-[.78rem] text-muted-foreground">{vh?.method}</p>}
      {vh && !history && vh.reason && <p className="mt-1.5 text-[.78rem] text-muted-foreground">No value history for {company.ticker} ({vh.reason}); the lines show today's values only.</p>}
    </ChartFrame>
    <ValueBacktest key={company.ticker} ticker={company.ticker} />
    </>
  )
})
