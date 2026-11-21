import { memo, useMemo } from 'react'
import type { AnyReady } from '../api/types'
import { priceValueOption } from '../charts/options'
import { fmtUsd } from '../format'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { chartHeight, ChartFrame } from './ChartFrame'

/** Memoised: re-renders when the live value changes, not on every slider frame (#77). */
export const PriceValueChart = memo(function PriceValueChart({ company, live, label = 'DCF' }: { company: AnyReady; live?: number; label?: string }) {
  const t = useChartTheme()
  const compact = useCompact()
  const height = chartHeight(compact)
  const sv = company.scenario_values
  const option = useMemo(
    () => priceValueOption({ t, prices: company.price_history, sv, live, label, price: company.price, compact, height }),
    [t, sv, company.price_history, company.price, live, label, compact, height],
  )
  const ref = useEChart(option)
  return (
    <ChartFrame
      chartRef={ref} option={option} title="Price vs value" sub="5y weekly" height={height} status={company.price_history.length ? 'ready' : 'empty'}
      message="No price history for this ticker."
      aria={`Price history against bear ${fmtUsd(sv.bear, 0)}, base ${fmtUsd(sv.base, 0)} and bull ${fmtUsd(sv.bull, 0)} values for ${company.ticker}; current price ${fmtUsd(company.price)}${live != null ? `, your ${label} value ${fmtUsd(live, 0)}` : ''}`}
    />
  )
})
