import * as Dialog from '@radix-ui/react-dialog'
import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Command as C } from 'cmdk'
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from '@/components/ui/command'
import { useTickerSearch } from '../hooks'
import { recent } from '../recent'
import { pickTicker } from '../search'
import { companyRoute, SCENARIO_KEYS, SHORTCUTS, TAB_LABEL, tickerPath } from '../shortcuts'
import { useAssumptions, useRI } from '../store'
import { TAB_IDS } from '../summary'
import type { Origin } from '../urlstate'

interface Action { id: string; label: string; hint?: string; run: () => void }

const GROUP = 'px-1 py-1 [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:uppercase [&_[cmdk-group-heading]]:tracking-wider [&_[cmdk-group-heading]]:text-muted-foreground'
const PANEL = 'fixed left-1/2 top-[12vh] z-50 w-[min(92vw,560px)] -translate-x-1/2 rounded-xl border border-border bg-card shadow-2xl outline-none'

/** Applies a scenario on whichever model the open company uses (DCF or residual income). */
function useScenario(ticker: string | null) {
  const fcff = useAssumptions((s) => (s.ticker === ticker ? s.applyScenario : null))
  const ri = useRI((s) => (s.ticker === ticker ? s.applyScenario : null))
  return ticker ? (fcff ?? ri) : null
}

/**
 * ⌘K / Ctrl+K (or "/") command palette (#73): jump to any ticker (keeping the current tab), recent tickers, tab and
 * scenario actions, Methodology and Glossary; plus the "?" shortcut sheet. Focus-trapped Radix dialogs: Escape closes
 * them and focus returns to where it was. Loaded on first use by PaletteHost, so it costs the entry bundle nothing.
 */
export default function CommandPalette({ open, setOpen, help, setHelp, returnFocus }: { open: boolean; setOpen: (o: boolean) => void; help: boolean; setHelp: (o: boolean) => void; returnFocus: () => HTMLElement | null }) {
  const [q, setQ] = useState('')
  const nav = useNavigate()
  const { pathname, search } = useLocation()
  const here = companyRoute(pathname)
  const scenario = useScenario(here?.ticker ?? null)
  const { data, settled } = useTickerSearch(open ? q : '')

  const close = () => { setOpen(false); setQ('') }
  const go = (path: string) => { close(); nav(path) }
  const typed = q.trim()
  const hits = typed && settled ? data ?? [] : []
  const matches = (s: string) => !typed || s.toLowerCase().includes(typed.toLowerCase())

  const actions: Action[] = [
    ...(here ? TAB_IDS.map((t, i): Action => ({ id: `tab:${t}`, label: `Go to ${TAB_LABEL[t]}`, hint: String(i + 1), run: () => { close(); nav({ pathname: `/c/${here.ticker}/${t}`, search }, { replace: true }) } })) : []),
    ...(here && scenario ? (Object.entries(SCENARIO_KEYS) as [string, Origin][]).map(([k, s]): Action => ({ id: `sc:${s}`, label: `Apply ${s} scenario`, hint: k.toUpperCase(), run: () => { close(); scenario(s) } })) : []),
    { id: 'page:search', label: 'Search page', run: () => go('/') },
    { id: 'page:methodology', label: 'Methodology: how values are calculated', run: () => go('/methodology') },
    { id: 'page:glossary', label: 'Glossary', run: () => go('/glossary') },
    { id: 'help', label: 'Keyboard shortcuts', hint: '?', run: () => { close(); setHelp(true) } },
  ].filter((a) => matches(a.label))
  const recents = typed ? [] : recent().filter((t) => t !== here?.ticker).slice(0, 5)

  return (
    <>
      <Dialog.Root open={open} onOpenChange={(o) => (o ? setOpen(true) : close())}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
          <Dialog.Content className={PANEL} aria-describedby={undefined} onCloseAutoFocus={(e) => { const el = returnFocus(); if (el?.isConnected) { e.preventDefault(); el.focus() } }}>
            <Dialog.Title className="sr-only">Command palette</Dialog.Title>
            <Command
              shouldFilter={false} loop label="Ticker, company or action" className="border-0"
              onKeyDown={(e) => { if (e.key === 'Enter' && typed && !hits.length && !e.nativeEvent.isComposing) { e.preventDefault(); go(tickerPath(pickTicker(q, data, settled), pathname)) } }}
            >
              <CommandInput autoFocus aria-label="Ticker, company or action" placeholder="Ticker, company or action…" value={q} onValueChange={setQ} />
              <CommandList className="max-h-[60vh]">
                <CommandEmpty>{typed ? <>No matches. Enter opens {typed.toUpperCase()}.</> : 'Type a ticker or an action.'}</CommandEmpty>
                {hits.length > 0 && (
                  <C.Group heading="Companies" className={GROUP}>
                    {hits.map((h) => (
                      <CommandItem key={h.ticker} value={`t:${h.ticker}`} onSelect={() => go(tickerPath(h.ticker, pathname))}>
                        <strong>{h.ticker}</strong> <span className="text-[.85em] text-muted-foreground">{h.name}</span>
                      </CommandItem>
                    ))}
                  </C.Group>
                )}
                {recents.length > 0 && (
                  <C.Group heading="Recent" className={GROUP}>
                    {recents.map((t) => <CommandItem key={t} value={`r:${t}`} onSelect={() => go(tickerPath(t, pathname))}><strong>{t}</strong></CommandItem>)}
                  </C.Group>
                )}
                {actions.length > 0 && (
                  <C.Group heading="Actions" className={GROUP}>
                    {actions.map((a) => (
                      <CommandItem key={a.id} value={a.id} onSelect={a.run}>
                        <span className="flex-1">{a.label}</span>{a.hint && <kbd className="rounded border border-border px-1.5 text-xs text-muted-foreground">{a.hint}</kbd>}
                      </CommandItem>
                    ))}
                  </C.Group>
                )}
              </CommandList>
            </Command>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <Dialog.Root open={help} onOpenChange={setHelp}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/40" />
          <Dialog.Content className={`${PANEL} p-5`} aria-describedby={undefined} onCloseAutoFocus={(e) => { const el = returnFocus(); if (el?.isConnected) { e.preventDefault(); el.focus() } }}>
            <Dialog.Title className="text-lg font-semibold">Keyboard shortcuts</Dialog.Title>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-5 gap-y-2 text-sm">
              {SHORTCUTS.map(([k, what]) => <div key={k} className="contents"><dt><kbd className="rounded border border-border px-1.5 py-0.5 font-mono text-xs">{k}</kbd></dt><dd className="m-0">{what}</dd></div>)}
            </dl>
            <Dialog.Close className="mt-4 rounded-md border border-input px-3 py-1.5 text-sm outline-ring focus-visible:outline-2">Close</Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  )
}
