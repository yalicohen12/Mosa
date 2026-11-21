import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Link } from 'react-router-dom'
import { useAnnounce } from '../announce'
import { companyError, computeError } from '../errors'

/** Valuation / sensitivity failure. Bad inputs are a warning next to the fields; server problems are critical with a Retry.
 *  Announcing (#80): a rejected input is read once through the app Announcer (the field texts are linked by aria-describedby,
 *  not live), so dragging deeper into an invalid range does not repeat it; only a request failure is its own alert. */
export function ComputeErrorAlert({ error, hasLast, onRetry }: { error: Error; hasLast: boolean; onRetry?: () => void }) {
  const v = computeError(error, hasLast)
  const input = v.kind === 'input'
  useAnnounce(input ? v.text : null, { debounceMs: 300, politeness: 'assertive' })
  return (
    <Alert variant={input ? 'warn' : 'critical'} role={input ? undefined : 'alert'} className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <span className="flex-1">{v.text}</span>
      {v.retryable && onRetry && <Button size="sm" variant="outline" onClick={onRetry}>Retry</Button>}
    </Alert>
  )
}

/** Company page could not load. "Unknown ticker" only for an unknown ticker; Retry only when retrying can help. */
export function CompanyLoadError({ error, ticker, onRetry }: { error: Error; ticker: string; onRetry: () => void }) {
  const v = companyError(error, ticker)
  return (
    <div className="flex flex-col items-center gap-4 px-4 py-12">
      <Alert variant={v.kind === 'missing' ? 'warn' : 'critical'} role="alert">{v.text}</Alert>
      {v.retryable ? <Button onClick={onRetry}>Retry</Button> : <Link className="text-primary" to="/">Search for another company</Link>}
    </div>
  )
}
