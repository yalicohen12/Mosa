import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Link } from 'react-router-dom'
import { companyError, computeError } from '../errors'

/** Valuation / sensitivity failure. Bad inputs are a warning next to the fields; server problems are critical with a Retry. */
export function ComputeErrorAlert({ error, hasLast, onRetry }: { error: Error; hasLast: boolean; onRetry?: () => void }) {
  const v = computeError(error, hasLast)
  return (
    <Alert variant={v.kind === 'input' ? 'warn' : 'critical'} role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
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
