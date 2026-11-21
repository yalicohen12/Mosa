import { useState, useSyncExternalStore } from 'react'

/**
 * Drag phase of the assumption sliders (#62, plan 06 §3). While a slider is being dragged (pointer down) or
 * stepped with the keyboard (until KEY_IDLE_MS without another key), results that the user is not looking at
 * mid-gesture are held back: valuations go out without the reverse DCF, and the sensitivity grid keeps the
 * last settled inputs. On release, one full request (reverse DCF + grid) goes out for the final value.
 */
export const KEY_IDLE_MS = 400

let pointer = false
let keyTimer: ReturnType<typeof setTimeout> | null = null
let dragging = false
const subs = new Set<() => void>()

function emit() {
  const next = pointer || keyTimer !== null
  if (next === dragging) return
  dragging = next
  subs.forEach((f) => f())
}

export function beginPointerDrag() {
  pointer = true
  emit()
  // a release outside the slider (or a cancelled gesture) still ends the drag
  const end = () => {
    window.removeEventListener('pointerup', end)
    window.removeEventListener('pointercancel', end)
    pointer = false
    emit()
  }
  window.addEventListener('pointerup', end)
  window.addEventListener('pointercancel', end)
}

/** Arrow/Page/Home/End on a slider: dragging until KEY_IDLE_MS passes without another step. */
export function keyStep() {
  if (keyTimer !== null) clearTimeout(keyTimer)
  keyTimer = setTimeout(() => {
    keyTimer = null
    emit()
  }, KEY_IDLE_MS)
  emit()
}

const subscribe = (f: () => void) => {
  subs.add(f)
  return () => { subs.delete(f) }
}

export function isDragging() {
  return dragging
}

export function useDragging() {
  return useSyncExternalStore(subscribe, isDragging, () => false)
}

/** `value` while no slider is being dragged; during a drag, the value from just before the drag started. */
export function useSettled<T>(value: T): T {
  const drag = useDragging()
  const [held, setHeld] = useState(value)
  // compared by content: callers often pass a fresh object with the same values on every render
  if (!drag && !Object.is(held, value) && JSON.stringify(held) !== JSON.stringify(value)) setHeld(value) // setState during render: React re-renders at once
  return drag ? held : value
}

/** Test helper: reset the module state between tests. */
export function resetDrag() {
  pointer = false
  if (keyTimer !== null) clearTimeout(keyTimer)
  keyTimer = null
  dragging = false
}
