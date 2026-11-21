import * as Dialog from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export const Sheet = Dialog.Root
export const SheetTitle = Dialog.Title
export const SheetDescription = Dialog.Description

/** Bottom sheet (shadcn Sheet, side="bottom" only): focus-trapped modal; Escape, the overlay or X close it. */
export function SheetContent({ className, children, closeLabel = 'Close', ...props }: ComponentProps<typeof Dialog.Content> & { closeLabel?: string }) {
  return (
    <Dialog.Portal>
      <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
      <Dialog.Content
        className={cn('fixed inset-x-0 bottom-0 z-50 flex max-h-[88dvh] flex-col rounded-t-xl border-t border-border bg-background shadow-xl outline-none', className)}
        {...props}
      >
        {children}
        <Dialog.Close aria-label={closeLabel} className="absolute right-2 top-2 grid size-9 cursor-pointer place-items-center rounded-md text-muted-foreground outline-ring hover:bg-accent focus-visible:outline-2">
          <X className="size-4" aria-hidden="true" />
        </Dialog.Close>
      </Dialog.Content>
    </Dialog.Portal>
  )
}
