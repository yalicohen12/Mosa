import type { ECharts, EChartsCoreOption } from 'echarts/core'
import { useMedia } from './media'
import { useEffect, useMemo, useRef, useState } from 'react'
import { chartMotion } from './charts/kit'
import { usePrefersReducedMotion } from './motion/useSpring'

// chart key -> CSS custom property (shadcn-style token names in index.css)
const VARS = {
  text: 'foreground', muted: 'muted-foreground', border: 'border', surface: 'card', accent: 'primary',
  under: 'undervalued', over: 'overvalued', warn: 'warn', 'chart-line': 'chart-line', 'heat-under': 'heat-under', 'heat-over': 'heat-over',
} as const
export type ChartTheme = Record<keyof typeof VARS, string>

const read = (): ChartTheme => {
  const cs = getComputedStyle(document.documentElement)
  return Object.fromEntries(Object.entries(VARS).map(([k, v]) => [k, cs.getPropertyValue(`--${v}`).trim()])) as ChartTheme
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

export { useMedia }
export const useCompact = () => useMedia('(max-width: 639px)')

// Merge mode: marks tween from their current state (series matched by id); replaceMerge makes series wholesale-replace so no stale marks linger.
const UPDATE = { replaceMerge: ['series'] }

/** Mounts an ECharts instance on the returned ref (lazy chunk) and applies `option` as an animated merge-mode update (plan 06 6). */
export function useEChart(option0: EChartsCoreOption, onClick?: (p: { value?: unknown }) => void) {
  const reduce = usePrefersReducedMotion()
  // high contrast / forced colours: ECharts decal patterns on bars and areas, so series differ by more than colour (#60).
  // The text alternative is our own aria-label and table, so ECharts' generated aria label stays off.
  const moreContrast = useMedia('(prefers-contrast: more)'), forced = useMedia('(forced-colors: active)') // both hooks always run
  const patterns = moreContrast || forced
  const option = useMemo(() => ({ ...chartMotion(reduce), aria: { enabled: patterns, label: { enabled: false }, decal: { show: patterns } }, ...option0 }), [option0, reduce, patterns])
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<ECharts | null>(null)
  const opt = useRef(option)
  opt.current = option
  const click = useRef(onClick)
  click.current = onClick
  useEffect(() => {
    let dead = false
    let ro: ResizeObserver | undefined
    import('./echartsSetup').then(({ echarts }) => {
      if (dead || !el.current) return
      const c = echarts.init(el.current)
      chart.current = c
      c.on('click', (p) => click.current?.(p as { value?: unknown }))
      c.setOption(opt.current, UPDATE)
      ro = new ResizeObserver(() => c.resize())
      ro.observe(el.current)
    })
    return () => { dead = true; ro?.disconnect(); chart.current?.dispose(); chart.current = null }
  }, [])
  useEffect(() => { chart.current?.setOption(option, UPDATE) }, [option])
  return el
}
