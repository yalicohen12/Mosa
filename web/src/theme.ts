import type { ECharts, EChartsCoreOption } from 'echarts/core'
import { useMedia } from './media'
import { useEffect, useMemo, useRef, useSyncExternalStore, type RefObject } from 'react'
import { chartMotion } from './charts/kit'
import { usePrefersReducedMotion } from './motion/useSpring'

// chart key -> CSS custom property (shadcn-style token names in index.css)
const VARS = {
  text: 'foreground', muted: 'muted-foreground', border: 'border', surface: 'card', accent: 'primary',
  under: 'undervalued', over: 'overvalued', warn: 'warn', 'chart-line': 'chart-line', 'heat-under': 'heat-under', 'heat-over': 'heat-over',
} as const
export type ChartTheme = Record<keyof typeof VARS, string>

// Elements that re-declare the colour tokens (a scoped theme such as the company panel). A chart reads the tokens of the
// nearest one, not the page root, so its ink matches the surface it sits on (#359).
const SCOPE = '.co-panel, .co-theme, [data-theme]'

// One cached theme per scope element and theme version: every chart in a scope shares one getComputedStyle read, and the
// cache is dropped whenever the colour scheme or a root theme attribute changes.
let version = 0
let cache = new WeakMap<Element, ChartTheme>()
const listeners = new Set<() => void>()

/** Reads the chart roles from the tokens in effect on `scope` (custom properties inherit, so the scope's values win). */
export function readChartTheme(scope: Element): ChartTheme {
  const cs = getComputedStyle(scope)
  return Object.fromEntries(Object.entries(VARS).map(([k, v]) => [k, cs.getPropertyValue(`--${v}`).trim()])) as ChartTheme
}

function themeFor(el: Element | null): ChartTheme {
  const scope = el?.closest(SCOPE) ?? document.documentElement
  let t = cache.get(scope)
  if (!t) { t = readChartTheme(scope); cache.set(scope, t) }
  return t
}

function invalidate() {
  version++
  cache = new WeakMap()
  listeners.forEach((f) => f())
}

let stop: (() => void) | undefined
function subscribe(f: () => void) {
  listeners.add(f)
  if (!stop) {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    mq.addEventListener('change', invalidate)
    const mo = typeof MutationObserver === 'undefined' ? undefined : new MutationObserver(invalidate)
    mo?.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class', 'style'] })
    stop = () => { mq.removeEventListener('change', invalidate); mo?.disconnect(); stop = undefined }
  }
  return () => { listeners.delete(f); if (listeners.size === 0) stop?.() }
}

/** Test hook: the theme version (bumped on every colour-scheme or root-theme change). */
export const chartThemeVersion = () => version

/**
 * Chart colours from the CSS tokens in effect where the chart is drawn. Pass the ref the chart mounts on (and hand the
 * same ref to useEChart). Before mount it falls back to the page root; React re-checks the snapshot after commit, so the
 * chart re-renders with its container's theme before ECharts draws. Re-read when the OS scheme or a root theme changes.
 */
export function useChartTheme(container?: RefObject<HTMLElement | null>): ChartTheme {
  return useSyncExternalStore(subscribe, () => themeFor(container?.current ?? null))
}

export { useMedia }
export const useCompact = () => useMedia('(max-width: 639px)')

// Merge mode: marks tween from their current state (series matched by id); replaceMerge makes series wholesale-replace so no stale marks linger.
const UPDATE = { replaceMerge: ['series'] }

/** Mounts an ECharts instance on the returned ref (lazy chunk) and applies `option` as an animated merge-mode update (plan 06 6). */
export function useEChart(option0: EChartsCoreOption, onClick?: (p: { value?: unknown }) => void, container?: RefObject<HTMLDivElement | null>) {
  const reduce = usePrefersReducedMotion()
  // high contrast / forced colours: ECharts decal patterns on bars and areas, so series differ by more than colour (#60).
  // The text alternative is our own aria-label and table, so ECharts' generated aria label stays off.
  const moreContrast = useMedia('(prefers-contrast: more)'), forced = useMedia('(forced-colors: active)') // both hooks always run
  const patterns = moreContrast || forced
  const option = useMemo(() => ({ ...chartMotion(reduce), aria: { enabled: patterns, label: { enabled: false }, decal: { show: patterns } }, ...option0 }), [option0, reduce, patterns])
  const own = useRef<HTMLDivElement>(null)
  const el = container ?? own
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
  }, [el]) // el is a ref object: stable for the component's life
  useEffect(() => { chart.current?.setOption(option, UPDATE) }, [option])
  return el
}
