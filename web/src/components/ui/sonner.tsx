import type { CSSProperties } from 'react'
import { Toaster as Sonner } from 'sonner'

/** Toasts on the card tokens; `system` follows prefers-color-scheme like the rest of the app. */
export const Toaster = () => (
  <Sonner
    theme="system" position="bottom-center" closeButton
    style={{ '--normal-bg': 'var(--popover)', '--normal-text': 'var(--popover-foreground)', '--normal-border': 'var(--input)' } as CSSProperties}
    toastOptions={{ classNames: { actionButton: '!bg-primary !text-primary-foreground !font-semibold', closeButton: '!bg-popover !text-popover-foreground !border-input' } }}
  />
)
