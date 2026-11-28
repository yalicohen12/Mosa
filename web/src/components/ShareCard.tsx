import { useMemo, useState } from 'react'
import { exportValuationFile } from '../api/client'
import type { Assumptions, MCConfig, MCResult, Model, RIAssumptions } from '../api/types'
import { download, fileName } from '../download'
import { notify } from '../lib/notify'
import { useResolvedTheme } from '../colorTheme'
import { buildCardSvg, CARD_H, CARD_W, svgToPng, type CardTheme } from '../shareCard'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Sub } from './Bits'

interface Props {
  ticker: string
  name?: string | null
  priceDate?: string | null
  model: Model
  result: MCResult
  assumptions: Assumptions | RIAssumptions | null
  config: MCConfig | null
}

const day = () => new Date().toISOString().slice(0, 10)

/** A 1200x675 card of this simulation for newsletters and posts, built in the browser (#24). */
export function ShareCard({ ticker, name, priceDate, model, result, assumptions, config }: Props) {
  const dark = useResolvedTheme() === 'dark' // the card starts in the app's theme (#49)
  const [theme, setTheme] = useState<CardTheme | null>(null)
  const th: CardTheme = theme ?? (dark ? 'dark' : 'light')
  const date = priceDate && /^\d{4}-\d{2}-\d{2}$/.test(priceDate) ? new Date(`${priceDate}T00:00:00`).toLocaleDateString('en-US', { dateStyle: 'medium' }) : priceDate
  const svg = useMemo(() => buildCardSvg({ ticker, name, priceDate: date, model, result }, th), [ticker, name, date, model, result, th])
  const preview = useMemo(() => `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`, [svg])
  const [busy, setBusy] = useState(false)
  const base = `${ticker}-${day()}-mosa-card-${th}`

  const png = async () => {
    setBusy(true)
    try {
      download(`${base}.png`, await svgToPng(svg))
    } catch (e) {
      void notify(`Could not make the PNG: ${e instanceof Error ? e.message : 'error'}. The SVG works everywhere.`, { kind: 'error' })
    } finally { setBusy(false) }
  }
  const json = async () => {
    if (!assumptions) return
    try {
      const f = await exportValuationFile(ticker, assumptions, { config, n: result.n, seed: result.seed })
      download(fileName(f), JSON.stringify(f, null, 2) + '\n')
    } catch (e) {
      void notify(`Export failed: ${e instanceof Error ? e.message : 'error'}`, { kind: 'error' })
    }
  }

  return (
    <Card aria-labelledby="share-title">
      <CardTitle id="share-title">Share this simulation <Sub>a {CARD_W}×{CARD_H} card with sources and the not-advice notice</Sub></CardTitle>
      <img src={preview} width={CARD_W} height={CARD_H} className="h-auto w-full max-w-[600px] rounded-md border border-border"
        alt={`Preview: ${ticker} Monte Carlo card. ${result.prob_above_price != null ? `${Math.round(result.prob_above_price * 100)}% chance value exceeds price.` : ''}`} />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-1.5 text-[.88rem]">
          Card theme
          <select className="rounded-md border border-border bg-card px-2 py-1" value={th} onChange={(e) => setTheme(e.target.value === 'dark' ? 'dark' : 'light')}>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </label>
        <Button variant="outline" disabled={busy} onClick={() => { void png() }}>{busy ? 'Rendering…' : 'Download PNG'}</Button>
        <Button variant="outline" onClick={() => download(`${base}.svg`, svg, 'image/svg+xml')}>Download SVG</Button>
        <Button variant="ghost" disabled={!assumptions} onClick={() => { void json() }}
          title="Your assumptions and this simulation's distributions and seed, so readers can reproduce it">With .mosa.json</Button>
      </div>
    </Card>
  )
}
