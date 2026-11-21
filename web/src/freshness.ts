import type { DataVersion } from './api/types'

const day = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString('en-US', { dateStyle: 'medium' })

/** "10-Q · Q3 FY2026, period ended Sep 27, 2026, filed Oct 31, 2026" */
export function filingText(dv: DataVersion): string {
  const f = dv.latest_filing
  if (!f) return 'no 10-K or 10-Q found'
  const period = f.fiscal_quarter ? `Q${f.fiscal_quarter} FY${f.fiscal_year}` : `FY${f.fiscal_year}`
  return `${f.form} · ${period}, period ended ${day(f.period_end)}, filed ${day(f.filed)}`
}

/** Coarse relative time for "checked … ago". */
export function ago(iso: string, now: number = Date.now()): string {
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000)
  if (s < 90) return 'just now'
  if (s < 90 * 60) return `${Math.round(s / 60)} min ago`
  if (s < 36 * 3600) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} days ago`
}

export const priceDay = (dv: DataVersion) => day(dv.prices_as_of)
