import type { ReactNode, Ref } from 'react'
import { Card, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { cn } from '@/lib/utils'
import { Sub } from './Bits'

export type ChartStatus = 'ready' | 'loading' | 'empty' | 'error'

/** Heights shared by the compact (< 640 px) and regular layouts; builders receive the matching pixel value for label de-collision. */
export const chartHeight = (compact: boolean, regular = 280, small = 240) => (compact ? small : regular)

/**
 * Card + title + chart canvas with a skeleton / empty / error state laid over it. The canvas element stays mounted
 * (ECharts needs it to init), the state covers it. `children` render below the canvas (legend, table toggle).
 */
export function ChartFrame({ chartRef, title, sub, aria, height, status = 'ready', message, className, children }: {
  chartRef: Ref<HTMLDivElement>; title: ReactNode; sub?: ReactNode; aria: string; height: number
  status?: ChartStatus; message?: ReactNode; className?: string; children?: ReactNode
}) {
  return (
    <Card className={className}>
      <CardTitle>{title} {sub && <Sub>{sub}</Sub>}</CardTitle>
      <div className="relative" style={{ height }}>
        <div ref={chartRef} className="size-full" role="img" aria-label={aria} aria-hidden={status !== 'ready' || undefined} />
        {status === 'loading' && <Skeleton className="absolute inset-0" />}
        {status === 'loading' && <span role="status" className="sr-only">Loading chart…</span>}
        {(status === 'empty' || status === 'error') && (
          <div role={status === 'error' ? 'alert' : 'status'} className={cn('absolute inset-0 flex items-center justify-center bg-card px-4 text-center text-[.9rem]', status === 'error' ? 'text-destructive' : 'text-muted-foreground')}>
            {message ?? (status === 'error' ? 'Could not load this chart.' : 'Nothing to show yet.')}
          </div>
        )}
      </div>
      {children}
    </Card>
  )
}
