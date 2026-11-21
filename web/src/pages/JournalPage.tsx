import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { getCalibration, listJournal } from '../api/client'
import type { Calibration } from '../api/types'
import { Card, CardTitle } from '@/components/ui/card'
import { JournalRow } from '../components/Journal'
import { JOURNAL_KEY } from '../journal'
import { Footer } from '../components/Shell'
import { fmtPct } from '../format'
import { useDocTitle } from '../hooks'

/** Stated probability (x) vs share that held (y), with the diagonal a calibrated journal follows. */
function CalibrationPlot({ c }: { c: Calibration }) {
  const pts = c.bins.filter((b) => b.n > 0 && b.stated != null && b.realised != null)
  const S = 220, pad = 28, x = (v: number) => pad + v * (S - 2 * pad), y = (v: number) => S - pad - v * (S - 2 * pad)
  return (
    <svg viewBox={`0 0 ${S} ${S}`} className="h-56 w-56" role="img" aria-label="Calibration curve: stated probability against the share of theses that held">
      <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} stroke="currentColor" strokeOpacity={0.3} strokeDasharray="4 3" />
      <line x1={x(0)} y1={y(0)} x2={x(1)} y2={y(0)} stroke="currentColor" strokeOpacity={0.5} />
      <line x1={x(0)} y1={y(0)} x2={x(0)} y2={y(1)} stroke="currentColor" strokeOpacity={0.5} />
      {pts.map((b) => <circle key={b.lo} cx={x(b.stated ?? 0)} cy={y(b.realised ?? 0)} r={3 + Math.min(6, b.n)} className="fill-primary" fillOpacity={0.75} />)}
      <text x={S / 2} y={S - 6} textAnchor="middle" className="fill-muted-foreground text-[10px]">stated probability</text>
      <text x={10} y={S / 2} textAnchor="middle" transform={`rotate(-90 10 ${S / 2})`} className="fill-muted-foreground text-[10px]">share that held</text>
    </svg>
  )
}

export default function JournalPage() {
  useDocTitle('Decision journal · Mosa')
  const list = useQuery({ queryKey: JOURNAL_KEY, queryFn: ({ signal }) => listJournal(undefined, signal) })
  const cal = useQuery({ queryKey: [...JOURNAL_KEY, 'calibration'], queryFn: ({ signal }) => getCalibration(signal) })
  const c = cal.data
  return (
    <div className="mx-auto max-w-[900px] px-4 py-6">
      <Link to="/" className="text-primary underline underline-offset-2">← Search</Link>
      <h1 className="mt-4 text-2xl font-semibold">Decision journal</h1>
      <p className="mt-1 text-sm text-muted-foreground">Theses you logged on company pages, with the probability you gave them. Mark each one when you know; after five, Mosa shows how calibrated your probabilities and Monte Carlo bands were.</p>
      <Card className="mt-4 p-4">
        <CardTitle>Your calibration</CardTitle>
        {c && <p className="mt-2 text-[.95rem]">{c.message}</p>}
        {c?.ready && (
          <div className="mt-3 flex flex-wrap items-start gap-6">
            <CalibrationPlot c={c} />
            <table className="text-right text-[.85rem] tabular-nums">
              <caption className="sr-only">Calibration by probability bucket</caption>
              <thead><tr className="text-muted-foreground"><th scope="col" className="pr-4 text-left font-normal">You said</th><th scope="col" className="pr-4 font-normal">Theses</th><th scope="col" className="pr-4 font-normal">Average stated</th><th scope="col" className="font-normal">Held</th></tr></thead>
              <tbody>{c.bins.map((b) => (
                <tr key={b.lo}><th scope="row" className="pr-4 text-left font-normal">{fmtPct(b.lo, 0)}–{fmtPct(b.hi, 0)}</th><td className="pr-4">{b.n}</td><td className="pr-4">{fmtPct(b.stated, 0)}</td><td>{fmtPct(b.realised, 0)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
        {c && c.band_reviews > 0 && (
          <p className="mt-3 text-[.88rem]">Monte Carlo bands checked: {c.band_reviews}. {c.band_hit_rate != null ? `Price inside P10–P90: ${fmtPct(c.band_hit_rate, 0)} (a calibrated band: ${fmtPct(c.band_expected, 0)}).` : 'Needs 5 checked bands for a hit rate.'}</p>
        )}
      </Card>
      <Card className="mt-4 p-4">
        <CardTitle>All theses</CardTitle>
        {list.data?.length === 0 && <p className="mt-2 text-sm text-muted-foreground">None yet. Open a company and use the Decision journal card on its Summary tab.</p>}
        {list.data && list.data.length > 0 && <ul className="mt-2">{list.data.map((e) => <JournalRow key={e.id} e={e} showTicker />)}</ul>}
      </Card>
      <Footer />
    </div>
  )
}
