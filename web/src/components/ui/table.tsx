import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

/** Wrapper scrolls horizontally so wide tables never push the page sideways. */
export const Table = ({ className, ...props }: ComponentProps<'table'>) => (
  <div className="overflow-x-auto"><table className={cn('w-full border-collapse text-sm tabular-nums', className)} {...props} /></div>
)
export const TableHeader = (p: ComponentProps<'thead'>) => <thead {...p} />
export const TableBody = (p: ComponentProps<'tbody'>) => <tbody {...p} />
export const TableRow = ({ className, ...props }: ComponentProps<'tr'>) => <tr className={cn('border-b border-border last:border-0', className)} {...props} />
export const TableHead = ({ className, ...props }: ComponentProps<'th'>) => <th className={cn('px-2.5 py-1 text-right font-medium first:text-left', className)} {...props} />
export const TableCell = ({ className, ...props }: ComponentProps<'td'>) => <td className={cn('px-2.5 py-1 text-right', className)} {...props} />
