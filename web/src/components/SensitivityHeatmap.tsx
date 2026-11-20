import { useMemo } from 'react'
import type { SensitivityGrid } from '../api/types'
import { fmtPct, fmtSignedPct, fmtUsd } from '../format'
import { Card, CardTitle } from '@/components/ui/card'
import { Sub } from './Bits'
import { useChartTheme, useEChart } from '../theme'

const axisFmt = (param: string, v: number) =>
  param === 'exit_ebitda_multiple' ? `${v.toFixed(1)}x` : param === 'terminal_growth' ? fmtPct(v, 2) : fmtPct(v, 1)
const label = (p: string) => ({ wacc: 'WACC', terminal_growth: 'g', revenue_growth_y1: 'Growth Y1', ebit_margin_target: 'Margin', exit_ebitda_multiple: 'Exit multiple', cost_of_equity: 'Ke', roe_end: 'Sustainable ROE' })[p] ?? p

type Cell = [number, number, number | null, number | null]

export function SensitivityHeatmap({ grid, stale, onPick }: { grid: SensitivityGrid | undefined; stale: boolean; onPick: (x: number, y: number, xp: string, yp: string) => void }) {
  const t = useChartTheme()
  const option = useMemo(() => {
    if (!grid) return {}
    const [by, bx] = grid.base_cell
    const data = grid.values.flatMap((row, yi) =>
      row.map((v, xi) => {
        const itemStyle: Record<string, unknown> = {}
        if (v == null) itemStyle.color = t.border
        if (yi === by && xi === bx) { itemStyle.borderColor = t.text; itemStyle.borderWidth = 2 }
        return { value: [xi, yi, v, grid.upside[yi][xi]] as Cell, itemStyle }
      }),
    )
    return {
      animation: false,
      grid: { left: 56, right: 8, top: 8, bottom: 40 },
      tooltip: {
        formatter: (p: { value: Cell }) => {
          const [xi, yi, v, u] = p.value
          return `${label(grid.x.param)} ${axisFmt(grid.x.param, grid.x.values[xi])}, ${label(grid.y.param)} ${axisFmt(grid.y.param, grid.y.values[yi])} → ${v == null ? 'n/a' : `${fmtUsd(v, 1)} (${fmtSignedPct(u, 0)})`}`
        },
      },
      xAxis: { type: 'category', data: grid.x.values.map((v) => axisFmt(grid.x.param, v)), name: label(grid.x.param), nameLocation: 'middle', nameGap: 26, nameTextStyle: { color: t.muted }, axisLabel: { color: t.muted }, axisLine: { show: false }, axisTick: { show: false } },
      yAxis: { type: 'category', data: grid.y.values.map((v) => axisFmt(grid.y.param, v)), name: label(grid.y.param), nameTextStyle: { color: t.muted }, axisLabel: { color: t.muted }, axisLine: { show: false }, axisTick: { show: false } },
      visualMap: { show: false, type: 'continuous', dimension: 3, min: -0.5, max: 0.5, inRange: { color: [t["heat-over"], t.surface, t["heat-under"]] }, outOfRange: { color: t.border } },
      series: [{
        type: 'heatmap', data,
        label: { show: true, color: t.text, fontSize: 11, formatter: (p: { value: Cell }) => (p.value[2] == null ? '' : `$${Math.round(p.value[2])}`) },
        itemStyle: { borderColor: t.surface, borderWidth: 1 },
      }],
    }
  }, [grid, t])
  const ref = useEChart(option, (p) => {
    if (!grid || !Array.isArray(p.value)) return
    const [xi, yi, v] = p.value as Cell
    if (v != null) onPick(grid.x.values[xi], grid.y.values[yi], grid.x.param, grid.y.param)
  })
  return (
    <Card className={stale ? 'opacity-60' : ''}>
      <CardTitle>Sensitivity <Sub>$/share; colour = upside vs price; click a cell to apply</Sub></CardTitle>
      <div ref={ref} className="h-[360px] w-full" role="img" aria-label="Sensitivity heatmap of value per share" />
    </Card>
  )
}
