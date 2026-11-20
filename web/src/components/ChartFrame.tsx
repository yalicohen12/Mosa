import * as Dialog from '@radix-ui/react-dialog'
import type { EChartsCoreOption } from 'echarts/core'
import { Maximize2, X } from 'lucide-react'
import { useState, type ReactNode, type Ref } from 'react'
import { useEChart } from '../theme'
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
export function ChartFrame({ chartRef, title, sub, aria, height, status = 'ready', message, className, children, option, name }: {
  chartRef: Ref<HTMLDivElement>; title: ReactNode; sub?: ReactNode; aria: string; height: number
  status?: ChartStatus; message?: ReactNode; className?: string; children?: ReactNode
  /** The same option the inline chart uses; when given (and status is ready) an Expand button opens it in a large dialog. */
  option?: EChartsCoreOption; name?: string
}) {
  const label = name ?? (typeof title === 'string' ? title : 'chart')
  return (
    <Card className={className}>
      <div className="flex items-start justify-between gap-2">
        <CardTitle>{title} {sub && <Sub>{sub}</Sub>}</CardTitle>
        {option && status === 'ready' && <ExpandButton option={option} name={label} aria={aria} />}
      </div>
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

/** Expand button + modal (Radix Dialog: focus trap, Esc / overlay / X close, labelled). Mounts a second chart only while open. */
function ExpandButton({ option, name, aria }: { option: EChartsCoreOption; name: string; aria: string }) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger aria-label={`Expand chart: ${name}`} title="Expand" className="grid size-7 shrink-0 cursor-pointer place-items-center rounded-md text-muted-foreground outline-ring hover:bg-accent focus-visible:outline-2">
        <Maximize2 className="size-4" aria-hidden="true" />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex h-[92dvh] w-[min(96vw,1280px)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-xl border border-border bg-background p-4 shadow-xl outline-none">
          <Dialog.Title className="mb-2 pr-10 text-base font-semibold">{name}</Dialog.Title>
          <Dialog.Description className="sr-only">{aria}</Dialog.Description>
          <Expanded option={option} aria={aria} />
          <Dialog.Close aria-label="Close expanded chart" className="absolute right-2 top-2 grid size-9 cursor-pointer place-items-center rounded-md text-muted-foreground outline-ring hover:bg-accent focus-visible:outline-2">
            <X className="size-4" aria-hidden="true" />
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

function Expanded({ option, aria }: { option: EChartsCoreOption; aria: string }) {
  const ref = useEChart(option)
  return <div ref={ref} className="min-h-0 w-full flex-1" role="img" aria-label={aria} />
}
