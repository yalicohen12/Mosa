import { useMemo } from 'react'
import type { AnyReady } from '../api/types'
import { fmtUsd } from '../format'
import { Card, CardTitle } from '@/components/ui/card'
import { Sub } from './Bits'
import { useChartTheme, useEChart } from '../theme'

export function PriceValueChart({ company, live, label = 'DCF' }: { company: AnyReady; live?: number; label?: string }) {
  const t = useChartTheme()
  const sv = company.scenario_values
  const option = useMemo(() => {
    const line = (y: number, label: string, color: string, type: 'solid' | 'dashed', position: 'insideEndTop' | 'insideStartTop' = 'insideEndTop') => ({
      yAxis: y, label: { formatter: label, color, position, fontSize: 11 },
      lineStyle: { color, type, width: type === 'solid' ? 1.5 : 1 },
    })
    const lines = [line(sv.bull, `Bull ${fmtUsd(sv.bull, 0)}`, t.muted, 'dashed'), line(sv.base, `Base ${fmtUsd(sv.base, 1)}`, t.muted, 'solid'), line(sv.bear, `Bear ${fmtUsd(sv.bear, 0)}`, t.muted, 'dashed')]
    if (live != null) lines.push(line(live, `Your ${label} ${fmtUsd(live, 1)}`, t.accent, 'solid', 'insideStartTop'))
    return {
      animation: false,
      grid: { left: 48, right: 16, top: 12, bottom: 24 },
      tooltip: { trigger: 'axis', valueFormatter: (v: number) => fmtUsd(v) },
      xAxis: { type: 'time', axisLine: { lineStyle: { color: t.border } }, axisLabel: { color: t.muted } },
      yAxis: { type: 'value', scale: true, axisLabel: { color: t.muted, formatter: '${value}' }, splitLine: { lineStyle: { color: t.border, opacity: 0.5 } } },
      series: [
        { name: 'Price', type: 'line', showSymbol: false, data: company.price_history, lineStyle: { color: t['chart-line'], width: 1.5 }, itemStyle: { color: t['chart-line'] }, areaStyle: { color: t['chart-line'], opacity: 0.08 } },
        {
          name: 'Value', type: 'line', data: [], silent: true,
          markLine: { symbol: 'none', silent: true, data: lines },
          markArea: { silent: true, itemStyle: { color: t.accent, opacity: 0.06 }, data: [[{ yAxis: sv.bear }, { yAxis: sv.bull }]] },
        },
      ],
    }
  }, [t, sv, company.price_history, live, label])
  const ref = useEChart(option)
  return (
    <Card>
      <CardTitle>Price vs value <Sub>5y weekly</Sub></CardTitle>
      <div ref={ref} className="h-[280px] w-full" role="img" aria-label={`Price history against bear, base and bull values for ${company.ticker}`} />
    </Card>
  )
}
