import { useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { isTyping, SCENARIO_KEYS, TAB_KEYS } from './shortcuts'
import type { Origin } from './urlstate'

/** Company-page keys (#73): 1-6 switch tabs (replacing history, like the tab bar), B / N / U apply the bear, base and
 *  bull scenarios. Never while typing or inside a dialog, and never with a modifier held. */
export function useCompanyKeys(ticker: string, applyScenario: (s: Origin) => void) {
  const nav = useNavigate()
  const { search } = useLocation()
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented || isTyping(document.activeElement)) return
      const tab = TAB_KEYS[e.key]
      if (tab) { nav({ pathname: `/c/${ticker}/${tab}`, search }, { replace: true }); return }
      const sc = SCENARIO_KEYS[e.key.toLowerCase()]
      if (sc) applyScenario(sc)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ticker, applyScenario, nav, search])
}
