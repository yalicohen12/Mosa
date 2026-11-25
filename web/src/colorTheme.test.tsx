import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import indexHtml from '../index.html?raw'
import { initColorTheme, parseThemePref, resolveTheme, setThemePref, THEME_COLOR, THEME_KEY, useResolvedTheme, useThemePref } from './colorTheme'

// #49 / ADR 032: System / Light / Dark, persisted, applied to <html data-theme> and the theme-color metas.

let osDark = false
const mqListeners = new Set<() => void>()
const realMatchMedia = window.matchMedia
function stubMatchMedia() {
  window.matchMedia = ((q: string) => ({
    get matches() { return q.includes('dark') ? osDark : false },
    media: q, onchange: null,
    addEventListener: (_: string, cb: () => void) => { mqListeners.add(cb) },
    removeEventListener: (_: string, cb: () => void) => { mqListeners.delete(cb) },
    addListener() {}, removeListener() {}, dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia
}
const flipOs = (dark: boolean) => { osDark = dark; mqListeners.forEach((f) => f()) }

function addMetas() {
  for (const media of ['(prefers-color-scheme: light)', '(prefers-color-scheme: dark)']) {
    const m = document.createElement('meta')
    m.name = 'theme-color'; m.media = media; document.head.append(m)
  }
}
const metaColours = () => [...document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')].map((m) => m.content)

let detach: () => void = () => {}
beforeEach(() => {
  localStorage.clear(); osDark = false; mqListeners.clear(); stubMatchMedia(); addMetas()
  detach = initColorTheme()
})
afterEach(() => {
  detach(); window.matchMedia = realMatchMedia
  document.querySelectorAll('meta[name="theme-color"]').forEach((m) => m.remove())
  delete document.documentElement.dataset.theme
})

describe('colour theme preference', () => {
  it('parses only known values and resolves System from the OS', () => {
    expect(parseThemePref('dark')).toBe('dark')
    expect(parseThemePref('purple')).toBe('system')
    expect(parseThemePref(null)).toBe('system')
    expect(resolveTheme('system', true)).toBe('dark')
    expect(resolveTheme('light', true)).toBe('light')
  })

  it('defaults to System, following the OS live without a subscriber', () => {
    expect(document.documentElement.dataset.theme).toBe('light')
    flipOs(true)
    expect(document.documentElement.dataset.theme).toBe('dark')
    // System keeps each media-scoped meta on its own colour
    expect(metaColours()).toEqual([THEME_COLOR.light, THEME_COLOR.dark])
  })

  it('persists an explicit choice, pins the metas and ignores the OS', () => {
    const { result } = renderHook(() => [useThemePref(), useResolvedTheme()] as const)
    act(() => setThemePref('dark'))
    expect(localStorage.getItem(THEME_KEY)).toBe('dark')
    expect(result.current).toEqual(['dark', 'dark'])
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(metaColours()).toEqual([THEME_COLOR.dark, THEME_COLOR.dark])
    act(() => flipOs(false))
    expect(document.documentElement.dataset.theme).toBe('dark')
  })

  it('System clears the stored key', () => {
    setThemePref('light')
    setThemePref('system')
    expect(localStorage.getItem(THEME_KEY)).toBeNull()
  })

  it('restores the stored choice on start and follows another tab', () => {
    detach()
    localStorage.setItem(THEME_KEY, 'dark')
    detach = initColorTheme()
    expect(document.documentElement.dataset.theme).toBe('dark')
    act(() => { window.dispatchEvent(new StorageEvent('storage', { key: THEME_KEY, newValue: 'light' })) })
    expect(document.documentElement.dataset.theme).toBe('light')
  })

  it('index.html applies the same key and colours before paint', () => {
    const html = indexHtml
    expect(html).toContain(`localStorage.getItem('${THEME_KEY}')`)
    expect(html).toContain(THEME_COLOR.light)
    expect(html).toContain(THEME_COLOR.dark)
    expect(html).toContain('<meta name="color-scheme" content="light dark" />')
  })
})
