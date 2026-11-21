import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, putVerdictThresholds, resetVerdictThresholds } from '../api/client'
import type { VerdictThresholdsOut } from '../api/gen/schemas'
import { Button } from '@/components/ui/button'
import { Footer } from '../components/Shell'
import { useDocTitle } from '../hooks'
import { parseThresholds, THRESHOLDS_KEY } from '../thresholds'
import { DEFAULT_MOS_OVERVALUED, DEFAULT_MOS_UNDERVALUED, setThresholds, useThresholds } from '../verdictConfig'

const toPct = (x: number) => String(Math.round(x * 1000) / 10)

export default function SettingsPage() {
  useDocTitle('Settings · Mosa')
  const th = useThresholds()
  const qc = useQueryClient()
  const [under, setUnder] = useState(toPct(th.under))
  const [over, setOver] = useState(toPct(th.over))
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const uid = useId(), oid = useId(), eid = useId()
  const apply = (d: VerdictThresholdsOut, text: string) => {
    setThresholds(d.mos_undervalued, d.mos_overvalued, !d.is_default)
    qc.setQueryData(THRESHOLDS_KEY, d)
    setUnder(toPct(d.mos_undervalued)); setOver(toPct(d.mos_overvalued))
    setErr(null); setMsg(text)
  }
  const fail = (e: unknown) => { setMsg(null); setErr(e instanceof ApiError ? e.message : 'Could not save the thresholds.') }
  const save = useMutation({ mutationFn: putVerdictThresholds, onSuccess: (d) => apply(d, 'Saved. Verdicts and value colours now use these thresholds.'), onError: fail })
  const reset = useMutation({ mutationFn: resetVerdictThresholds, onSuccess: (d) => apply(d, 'Reset to the defaults.'), onError: fail })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const p = parseThresholds(under, over)
    if (!p.ok) { setMsg(null); setErr(p.error); return }
    save.mutate({ mos_undervalued: p.under, mos_overvalued: p.over })
  }
  const busy = save.isPending || reset.isPending
  const field = 'w-24 rounded-md border border-input bg-background px-2 py-1.5 text-right tabular-nums'
  return (
    <div className="mx-auto max-w-[760px] px-4 py-6">
      <Link to="/" className="text-primary underline underline-offset-2">← Search</Link>
      <h1 className="mt-4 text-2xl font-semibold">Settings</h1>
      <section aria-labelledby="s-verdict" className="mt-6 rounded-[10px] border border-border bg-card px-4 py-4">
        <h2 id="s-verdict" className="text-lg font-semibold">Verdict thresholds</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Margin of safety = 1 − price ÷ value. A company reads Undervalued when its margin of safety is at or above the first
          threshold, Overvalued at or below the second, and Fair in between. The same bands colour every value in the app.
          These are your display settings on a model output, not buy or sell signals.
        </p>
        <form onSubmit={submit} className="mt-4 flex flex-wrap items-end gap-4" aria-describedby={err ? eid : undefined} noValidate>
          <label htmlFor={uid} className="flex flex-col gap-1 text-sm">Undervalued at or above
            <span className="flex items-center gap-1"><input id={uid} inputMode="decimal" className={field} value={under} onChange={(e) => setUnder(e.target.value)} aria-invalid={!!err} />%</span>
          </label>
          <label htmlFor={oid} className="flex flex-col gap-1 text-sm">Overvalued at or below
            <span className="flex items-center gap-1"><input id={oid} inputMode="decimal" className={field} value={over} onChange={(e) => setOver(e.target.value)} aria-invalid={!!err} />%</span>
          </label>
          <Button type="submit" variant="default" disabled={busy}>Save</Button>
          <Button type="button" variant="outline" disabled={busy || !th.custom} onClick={() => reset.mutate()}>
            Reset to {toPct(DEFAULT_MOS_UNDERVALUED)}% / {toPct(DEFAULT_MOS_OVERVALUED).replace('-', '−')}%
          </Button>
        </form>
        <div aria-live="polite" className="mt-3 text-sm">
          {err && <p id={eid} className="text-destructive">{err}</p>}
          {msg && <p>{msg}</p>}
        </div>
        <p className="mt-3 text-xs text-muted-foreground">
          Now: {th.custom ? 'your thresholds' : 'the defaults'}, Undervalued at +{toPct(th.under)}% or more, Overvalued at {toPct(th.over).replace('-', '−')}% or less.
          Stored on this Mosa install only.
        </p>
      </section>
      <Footer />
    </div>
  )
}
