import { useMutation, useQueryClient } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import { refreshCompany } from '../api/client'
import type { CompanyReady, CompanyRI } from '../api/types'
import { ago, filingText, priceDay } from '../freshness'
import { notify } from '../lib/notify'
import { Button } from '@/components/ui/button'

/** Which filing and price date the numbers use, how fresh that is, and a Refresh button (#13). */
export function FreshnessStrip({ company }: { company: CompanyReady | CompanyRI }) {
  const qc = useQueryClient()
  const t = company.ticker
  const refresh = useMutation({
    mutationFn: () => refreshCompany(t),
    onSuccess: (c) => {
      qc.setQueryData(['company', t], c)
      void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'company' && q.queryKey[1] === t })
      const same = c.status === 'ready' && c.data_version?.latest_filing?.filed === company.data_version?.latest_filing?.filed
      void notify(same ? `${t} is up to date: no new 10-K or 10-Q` : `${t} updated with its latest filing`, { kind: 'success' })
    },
    onError: (e) => { void notify(`${t} not refreshed: ${e instanceof Error ? e.message : 'error'}`, { kind: 'error' }) },
  })
  const dv = company.data_version
  if (!dv) return null
  return (
    <p className="mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-[.8rem] text-muted-foreground" aria-label="Data freshness">
      <span><span className="font-medium text-foreground">Fundamentals:</span> {filingText(dv)}</span>
      <span aria-hidden>·</span>
      <span><span className="font-medium text-foreground">Prices:</span> {priceDay(dv)}</span>
      <span aria-hidden>·</span>
      <span>checked {ago(dv.fundamentals_as_of)}</span>
      <Button size="sm" variant="ghost" onClick={() => refresh.mutate()} disabled={refresh.isPending} aria-busy={refresh.isPending}>
        <RefreshCw aria-hidden className={refresh.isPending ? 'animate-spin motion-reduce:animate-none' : undefined} />
        {refresh.isPending ? 'Refreshing…' : 'Refresh'}
      </Button>
      <span className="sr-only" aria-live="polite">{refresh.isPending ? `Refreshing ${t}` : ''}</span>
    </p>
  )
}
