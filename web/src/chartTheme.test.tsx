import { act, cleanup, render } from '@testing-library/react'
import { useRef } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useChartTheme, type ChartTheme } from './theme'

window.matchMedia ??= ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false })) as typeof window.matchMedia

// #359: a chart reads the colour tokens of the element it sits in (a scoped theme such as the company panel), not the
// page root, and every chart in one scope shares one getComputedStyle read per theme change.

function Probe({ onTheme }: { onTheme: (t: ChartTheme) => void }) {
  const box = useRef<HTMLDivElement>(null)
  onTheme(useChartTheme(box))
  return <div ref={box} />
}

const scoped = (children: React.ReactNode) => <div data-theme="dark" style={{ '--foreground': '#d7dee6' } as React.CSSProperties}>{children}</div>

afterEach(() => { cleanup(); document.documentElement.style.removeProperty('--foreground'); vi.restoreAllMocks() })

describe('useChartTheme', () => {
  it('resolves tokens from the chart container scope, not the page root', () => {
    document.documentElement.style.setProperty('--foreground', '#16191c')
    const seen: string[] = []
    render(<>
      <Probe onTheme={(t) => seen.push(`root:${t.text}`)} />
      {scoped(<Probe onTheme={(t) => seen.push(`scoped:${t.text}`)} />)}
    </>)
    expect(seen.at(-1)).toBe('scoped:#d7dee6')
    expect(seen.filter((s) => s.startsWith('root:')).at(-1)).toBe('root:#16191c')
  })

  it('reads each scope once and again only after a theme change', () => {
    const spy = vi.spyOn(window, 'getComputedStyle')
    render(scoped(<><Probe onTheme={() => {}} /><Probe onTheme={() => {}} /><Probe onTheme={() => {}} /></>))
    const scopedReads = () => spy.mock.calls.filter(([el]) => (el as Element).getAttribute?.('data-theme') === 'dark' && (el as Element) !== document.documentElement).length
    expect(scopedReads()).toBe(1)
    act(() => { document.documentElement.setAttribute('data-theme', 'dark') })
    // MutationObserver callbacks are microtasks
    return Promise.resolve().then(() => {
      act(() => {})
      expect(scopedReads()).toBe(2)
      document.documentElement.removeAttribute('data-theme')
    })
  })
})
