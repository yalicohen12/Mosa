import { memo, useMemo, useRef, useState } from 'react'
import type { SensitivityGrid } from '../api/types'
import { axisFmt, heatCss, heatmapOption, HEAT_RANGE, lerpGrid, naReason, naText, paramLabel } from '../charts/options'
import { fmtSignedPct, fmtUsd } from '../format'
import { useTween } from '../motion/useTween'
import { PENDING_DELAY_MS } from '../motion/tokens'
import { useDelayedFlag } from '../motion/useDelayedFlag'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useChartTheme, useCompact, useEChart } from '../theme'
import { chartHeight, ChartFrame } from './ChartFrame'

type Cell = [number, number, number | null, number | null]

/** Real table of buttons: the keyboard and screen-reader twin of the canvas (each cell applies like a click does). */
function HeatTable({ grid, onPick }: { grid: SensitivityGrid; onPick: (xi: number, yi: number) => void }) {
  const [by, bx] = grid.base_cell
  const xl = paramLabel(grid.x.param), yl = paramLabel(grid.y.param)
  return (
    <div className="mt-2 overflow-x-auto">
      <table className="w-full border-separate border-spacing-0.5 text-[.8rem] tabular-nums">
        <caption className="sr-only">Value per share by {xl} (columns) and {yl} (rows); activate a cell to apply those assumptions</caption>
        <thead><tr><th scope="col" className="px-1 text-left font-normal text-muted-foreground">{yl} \ {xl}</th>{grid.x.values.map((v, i) => <th key={i} scope="col" className="px-1 font-semibold">{axisFmt(grid.x.param, v)}</th>)}</tr></thead>
        <tbody>
          {grid.values.map((row, yi) => (
            <tr key={yi}>
              <th scope="row" className="px-1 text-left font-semibold">{axisFmt(grid.y.param, grid.y.values[yi])}</th>
              {row.map((v, xi) => {
                const u = grid.upside[yi][xi], base = yi === by && xi === bx
                const text = v == null ? 'n/a' : `$${Math.round(v)}`
                const why = v == null ? naReason(grid, yi, xi) : undefined
                return (
                  <td key={xi} className="p-0">
                    <button
                      type="button" disabled={v == null} onClick={() => onPick(xi, yi)} style={{ background: v == null ? NA_BG : heatCss(u) }} title={why}
                      aria-label={`${xl} ${axisFmt(grid.x.param, grid.x.values[xi])}, ${yl} ${axisFmt(grid.y.param, grid.y.values[yi])}: ${v == null ? `not available, ${why}` : `${fmtUsd(v, 1)} per share, ${fmtSignedPct(u, 0)} versus price${base ? ', base case' : ''}. Apply`}.`}
                      className={cn('w-full min-w-11 cursor-pointer rounded px-1 py-1.5 text-foreground outline-ring transition-transform duration-[120ms] hover:scale-[1.04] focus-visible:outline-2 focus-visible:outline-offset-1 active:scale-95 disabled:cursor-default disabled:opacity-60 motion-reduce:transition-none', base && 'outline outline-2 outline-foreground')}
                    >{text}</button>
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Hatched background for infeasible cells, matching the canvas decal. */
const NA_BG = 'repeating-linear-gradient(135deg, var(--card) 0 4px, var(--border) 4px 5px)'

/** Distinct reasons among the empty cells, for the legend. */
const naReasons = (g: SensitivityGrid) => [...new Set(g.values.flatMap((row, yi) => row.flatMap((v, xi) => (v == null ? [g.na_reason?.[yi]?.[xi] ?? 'invalid'] : []))))]

const pct = (u: number) => `${u > 0 ? '+' : u < 0 ? '−' : ''}${Math.round(Math.abs(u) * 100)}%`

export const SensitivityHeatmap = memo(function SensitivityHeatmap({ grid, stale, error, onPick }: { grid: SensitivityGrid | undefined; stale: boolean; error?: unknown; onPick: (x: number, y: number, xp: string, yp: string) => void }) {
  const box = useRef<HTMLDivElement>(null) // the chart mounts here; its theme is read here (#359)
  const t = useChartTheme(box)
  const compact = useCompact()
  const height = chartHeight(compact, 360, 320)
  const [table, setTable] = useState(false)
  // colour/number continuity: cells morph from the previous grid (reduced motion: instant)
  const shown = useTween(useMemo(() => grid && { v: grid.values, u: grid.upside }, [grid]), (a, b, k) => (a && b ? { v: lerpGrid(a.v, b.v, k)!, u: lerpGrid(a.u, b.u, k)! } : b))
  const option = useMemo(() => (grid && shown ? heatmapOption({ t, grid, values: shown.v, upside: shown.u, compact }) : {}), [grid, shown, t, compact])
  const pick = (xi: number, yi: number) => grid && grid.values[yi][xi] != null && onPick(grid.x.values[xi], grid.y.values[yi], grid.x.param, grid.y.param)
  const ref = useEChart(option, (p) => {
    if (Array.isArray(p.value)) { const [xi, yi] = p.value as Cell; pick(xi, yi) }
  }, box)
  const pending = useDelayedFlag(stale, PENDING_DELAY_MS)
  const flat = grid?.values.flat().filter((v): v is number => v != null) ?? []
  return (
    <ChartFrame
      chartRef={ref} className={cn('transition-opacity duration-[220ms] motion-reduce:transition-none', pending && 'opacity-85')}
      title="Sensitivity" sub="$/share; colour = upside vs price; click a cell to apply" height={height}
      status={error && !grid ? 'error' : grid ? 'ready' : 'loading'} message="Sensitivity unavailable for these inputs."
      aria={grid ? `Sensitivity heatmap of value per share by ${paramLabel(grid.x.param)} and ${paramLabel(grid.y.param)}: ${fmtUsd(Math.min(...flat), 0)} to ${fmtUsd(Math.max(...flat), 0)}, base case ${fmtUsd(grid.values[grid.base_cell[0]][grid.base_cell[1]] ?? 0, 0)}. A table version follows.` : 'Sensitivity heatmap of value per share'}
    >
      {grid && <>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[.78rem] text-muted-foreground">
          <div className="flex min-w-48 flex-1 flex-col gap-0.5" aria-hidden="true">
            <div className="h-2 rounded-sm border border-border" style={{ background: 'linear-gradient(to right, var(--heat-over), var(--card), var(--heat-under))' }} />
            <div className="flex justify-between tabular-nums"><span>{pct(-HEAT_RANGE)} (overvalued)</span><span>0% = price</span><span>{pct(HEAT_RANGE)} (undervalued)</span></div>
          </div>
          <span className="flex items-center gap-1.5"><i className="inline-block size-3 rounded-sm border-2 border-foreground" aria-hidden="true" />Base case</span>
          {naReasons(grid).length > 0 && (
            <span className="flex basis-full items-start gap-1.5">
              <i className="mt-0.5 inline-block size-3 shrink-0 rounded-sm border border-border" style={{ background: NA_BG }} aria-hidden="true" />
              <span>n/a: {naReasons(grid).map(naText).join('; ')}.</span>
            </span>
          )}
          <Button variant="link" aria-expanded={table} onClick={() => setTable((v) => !v)}>{table ? 'Hide table' : 'View as table'}</Button>
        </div>
        {table && <HeatTable grid={grid} onPick={pick} />}
      </>}
    </ChartFrame>
  )
})
