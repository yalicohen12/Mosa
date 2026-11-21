import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router-dom'
import { pageKey } from '../pageKey'

const typing = (el: Element | null) =>
  !!el && el !== document.body && (el.matches('input, textarea, select, [contenteditable=""], [contenteditable="true"]') || el.closest('[role="dialog"]') !== null)

/** Moves focus to the new page's <h1> after a client-side navigation, as a full page load would (screen readers announce
 *  the page, and keyboard users continue from its top). The company heading appears only once data loads, so this waits
 *  for it (up to 15 s). Not on the first load, and never while the user is typing somewhere. */
export function RouteFocus() {
  const { pathname, hash } = useLocation()
  const key = pageKey(pathname)
  const first = useRef(true)
  useEffect(() => {
    // A deep link to an anchor (e.g. /methodology#m-mc) focuses that section instead, on first load too: the route is
    // lazy, so the browser's own anchor scroll runs before the target exists.
    const id = hash ? decodeURIComponent(hash.slice(1)) : ''
    if (first.current) { first.current = false; if (!id) return }
    const focusHeading = () => {
      const h = id ? document.getElementById(id) : document.querySelector<HTMLElement>('main h1, h1')
      if (!h) return false
      if (!typing(document.activeElement)) {
        if (!h.hasAttribute('tabindex')) h.setAttribute('tabindex', '-1')
        h.focus()
      }
      return true
    }
    if (focusHeading()) return
    const mo = new MutationObserver(() => { if (focusHeading()) stop() })
    const timer = setTimeout(() => stop(), 15_000)
    function stop() { mo.disconnect(); clearTimeout(timer) }
    mo.observe(document.body, { childList: true, subtree: true })
    return stop
  }, [key, hash])
  return null
}
