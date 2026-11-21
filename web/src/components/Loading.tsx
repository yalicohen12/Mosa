import { LoaderCircle } from 'lucide-react'
import type { ReactNode } from 'react'
import { Skeleton } from '@/components/ui/skeleton'

/** Polite status line with a spinner; `skeleton` adds placeholder blocks where the content will land. */
export function Loading({ children, skeleton }: { children: ReactNode; skeleton?: 'page' | 'tab' | 'results' }) {
  return (
    <div className="flex flex-col items-center gap-4 px-4 py-12 text-center">
      <div role="status" className="flex items-center gap-2"><LoaderCircle className="size-[18px] animate-spin text-primary motion-reduce:animate-none" aria-hidden="true" />{children}</div>
      {skeleton === 'page' && (
        <div className="grid w-full gap-3.5 min-[1100px]:grid-cols-[340px_minmax(0,1fr)]" aria-hidden="true">
          <Skeleton className="h-96" /><div className="grid gap-3.5"><Skeleton className="h-72" /><Skeleton className="h-48" /></div>
        </div>
      )}
      {/* DCF results: about the bridge + forecast heights, so the first result does not shift the page (CLS, #77) */}
      {skeleton === 'results' && <div className="grid w-full gap-3.5" aria-hidden="true"><Skeleton className="h-80" /><Skeleton className="h-96" /></div>}
      {skeleton === 'tab' && <div className="grid w-full gap-3.5" aria-hidden="true"><Skeleton className="h-40" /><Skeleton className="h-64" /></div>}
    </div>
  )
}
