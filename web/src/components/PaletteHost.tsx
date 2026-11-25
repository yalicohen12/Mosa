import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { OPEN_PALETTE } from '../nav'
import { isTyping } from '../shortcuts'

const CommandPalette = lazy(() => import('./CommandPalette'))

/** Global ⌘K / Ctrl+K, "/" and "?" keys. The palette itself loads on first use, so the Search route's first load is unchanged. */
export function PaletteHost() {
  const [open, setOpen] = useState(false)
  const [help, setHelp] = useState(false)
  const [used, setUsed] = useState(false)
  // Radix only returns focus to a Dialog.Trigger; these dialogs open from the keyboard, so remember where focus was
  const back = useRef<HTMLElement | null>(null)
  useEffect(() => {
    const remember = () => { if (document.activeElement instanceof HTMLElement && !document.activeElement.closest('[role="dialog"]')) back.current = document.activeElement }
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); remember(); setUsed(true); setOpen((o) => !o); return }
      if (e.metaKey || e.ctrlKey || e.altKey || isTyping(document.activeElement)) return
      if (e.key === '/') { e.preventDefault(); remember(); setUsed(true); setOpen(true) }
      else if (e.key === '?') { e.preventDefault(); remember(); setUsed(true); setHelp(true) }
    }
    const onOpen = () => { remember(); setUsed(true); setOpen(true) } // the app bar's search button (#394)
    window.addEventListener('keydown', onKey)
    window.addEventListener(OPEN_PALETTE, onOpen)
    return () => { window.removeEventListener('keydown', onKey); window.removeEventListener(OPEN_PALETTE, onOpen) }
  }, [])
  if (!used) return null
  return <Suspense fallback={null}><CommandPalette open={open} setOpen={setOpen} help={help} setHelp={setHelp} returnFocus={() => back.current} /></Suspense>
}
