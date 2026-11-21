import { memo, useMemo } from 'react'
import type { AnyReady } from '../api/types'
import { priceValueOption } from '../charts/options'
import { fmtUsd } from '../format'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { chartHeight, ChartFrame } from './ChartFrame'

const position = (p: number, bear: number, bull: number) =>
  p > bull ? 'the price is above even the bull case' : p < bear ? 'the price is below even the bear case' : 'the price sits inside the range'

/** Memoised: re-renders when the live value changes, not on every slider frame (#77). */
/** `label` is the headline value's canonical name (mosaValue.valueName): "Mosa value" or "Your value". */
export const PriceValueChart = memo(function PriceValueChart({ company, live, label = 'Mosa value' }: { company: AnyReady; live?: number; label?: string }) {
  const t = useChartTheme()
  const compact = useCompact()
  const height = chartHeight(compact)
  const sv = company.scenario_values
  const option = useMemo(
    () => priceValueOption({ t, prices: company.price_history, sv, live, label, price: company.price, compact, height }),
    [t, sv, company.price_history, company.price, live, label, compact, height],
  )
  const ref = useEChart(option)
  // monthly closes (every 4th weekly point, newest first) keep the table readable; the chart has the weekly detail
  const table = useMemo(() => ({
    caption: `${company.ticker} monthly closing price`, head: ['Week of', 'Close'],
    rows: company.price_history.filter((_, i, a) => (a.length - 1 - i) % 4 === 0).reverse().map(([d, c]) => [d, fmtUsd(c)]),
  }), [company.ticker, company.price_history])
  return (
    <ChartFrame
      chartRef={ref} option={option} title="Price vs value" sub="5y weekly" height={height} status={company.price_history.length ? 'ready' : 'empty'}
      message="No price history for this ticker."
      aria={`Price history against bear ${fmtUsd(sv.bear, 0)}, base ${fmtUsd(sv.base, 0)} and bull ${fmtUsd(sv.bull, 0)} values for ${company.ticker}; current price ${fmtUsd(company.price)}${live != null ? `, ${label.toLowerCase()} ${fmtUsd(live, 0)}` : ''}`}
      summary={<>Price {fmtUsd(company.price, 0)} against a bear-to-bull range of {fmtUsd(sv.bear, 0)} to {fmtUsd(sv.bull, 0)}{live != null && <>; {label.toLowerCase()} {fmtUsd(live, 0)}</>}; {position(company.price, sv.bear, sv.bull)}.</>}
      table={table}
    />
  )
})
