import type { CSSProperties } from 'react'
import { Toaster as Sonner } from 'sonner'
import { useResolvedTheme } from '../../colorTheme'

/** Toasts on the card tokens, in the app's resolved theme (System / Light / Dark, #49). */
export const Toaster = () => (
  <Sonner
    theme={useResolvedTheme()} position="bottom-center" closeButton
    style={{ '--normal-bg': 'var(--popover)', '--normal-text': 'var(--popover-foreground)', '--normal-border': 'var(--input)' } as CSSProperties}
    toastOptions={{ classNames: { actionButton: '!bg-primary !text-primary-foreground !font-semibold', closeButton: '!bg-popover !text-popover-foreground !border-input' } }}
  />
)
