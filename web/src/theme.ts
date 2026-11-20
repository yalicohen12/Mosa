import * as echarts from 'echarts/core'
import { BarChart, HeatmapChart, LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef, useState } from 'react'

echarts.use([BarChart, LineChart, ScatterChart, HeatmapChart, GridComponent, LegendComponent, TooltipComponent, MarkLineComponent, MarkAreaComponent, VisualMapComponent, CanvasRenderer])

const VARS = ['text', 'muted', 'border', 'surface', 'accent', 'pos', 'neg', 'warn', 'chart-line'] as const
export type ChartTheme = Record<(typeof VARS)[number], string>

const read = (): ChartTheme => {
  const cs = getComputedStyle(document.documentElement)
  return Object.fromEntries(VARS.map((v) => [v, cs.getPropertyValue(`--${v}`).trim()])) as ChartTheme
}

/** Chart colours come from CSS variables; re-read when the OS colour scheme flips. */
export function useChartTheme(): ChartTheme {
  const [t, setT] = useState(read)
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const f = () => setT(read())
    mq.addEventListener('change', f)
    return () => mq.removeEventListener('change', f)
  }, [])
  return t
}

export function useEChart(option: echarts.EChartsCoreOption, onClick?: (p: { value?: unknown }) => void) {
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const click = useRef(onClick)
  click.current = onClick
  useEffect(() => {
    const c = echarts.init(el.current!)
    chart.current = c
    c.on('click', (p) => click.current?.(p as { value?: unknown }))
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current!)
    return () => { ro.disconnect(); c.dispose(); chart.current = null }
  }, [])
  useEffect(() => { chart.current?.setOption(option, true) }, [option])
  return el
}
