import { lazy, Suspense, useEffect } from 'react'
import type { ExternalToast } from 'sonner'

// sonner (toast library) is ~5 kB gzip and only needed after a click, so it loads as its own chunk and never counts toward first load.
let ready: () => void
const mounted = new Promise<void>((r) => { ready = r })
const Toaster = lazy(() => import('@/components/ui/sonner').then((m) => ({ default: m.Toaster })))

function Mounted() {
  useEffect(() => { ready() }, [])
  return null
}

/** Render once per page that shows toasts. */
export const NotifyHost = () => <Suspense fallback={null}><Toaster /><Mounted /></Suspense>

/** Show a toast (waits for the host to be mounted, so an early call is not lost). */
export async function notify(message: string, opts?: ExternalToast & { kind?: 'success' | 'error' }) {
  const [{ toast }] = await Promise.all([import('sonner'), mounted])
  const { kind, ...rest } = opts ?? {}
  return kind === 'success' ? toast.success(message, rest) : kind === 'error' ? toast.error(message, rest) : toast(message, rest)
}

export async function dismissToast(id: string) {
  const { toast } = await import('sonner')
  toast.dismiss(id)
}
