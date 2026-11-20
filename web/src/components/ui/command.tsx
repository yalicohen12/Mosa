import { Command as C } from 'cmdk'
import { Search } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export const Command = ({ className, ...props }: ComponentProps<typeof C>) => (
  <C className={cn('flex flex-col overflow-hidden rounded-lg border border-input bg-card text-card-foreground', className)} {...props} />
)
export const CommandInput = ({ className, ...props }: ComponentProps<typeof C.Input>) => (
  <div className="flex items-center gap-2 px-3">
    <Search className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
    <C.Input className={cn('h-11 w-full bg-transparent text-base outline-none placeholder:text-muted-foreground', className)} {...props} />
  </div>
)
export const CommandList = ({ className, ...props }: ComponentProps<typeof C.List>) => <C.List className={cn('max-h-80 overflow-y-auto border-t border-border p-1', className)} {...props} />
export const CommandEmpty = ({ className, ...props }: ComponentProps<typeof C.Empty>) => <C.Empty className={cn('px-3 py-3 text-sm text-muted-foreground', className)} {...props} />
export const CommandItem = ({ className, ...props }: ComponentProps<typeof C.Item>) => (
  <C.Item className={cn('flex cursor-pointer items-baseline gap-2 rounded-md px-3 py-2 data-[selected=true]:bg-accent', className)} {...props} />
)
