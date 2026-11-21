import { ChevronDown, ChevronRight, ExternalLink, ListTree } from 'lucide-react'
import { useMemo, useRef, useState, type KeyboardEvent } from 'react'
import type { Provenance, ProvNode } from '../api/types'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetTitle } from '@/components/ui/sheet'
import { fmtM, fmtUsd } from '../format'
import { useProvenance } from '../hooks'
import { ComputeErrorAlert } from './ErrorAlert'
import { Loading } from './Loading'

const show = (n: ProvNode) => (n.unit === 'usd_per_share' ? fmtUsd(n.value) : n.unit === 'shares_m' ? `${fmtM(n.value)}M` : `$${fmtM(n.value)}M`)

/** Rows in display order: the node, its depth, and its children only while it is expanded. */
export function visibleRows(p: Pick<Provenance, 'root' | 'nodes'>, open: ReadonlySet<string>): { node: ProvNode; level: number }[] {
  const by = new Map(p.nodes.map((n) => [n.id, n]))
  const out: { node: ProvNode; level: number }[] = []
  const walk = (id: string, level: number) => {
    const node = by.get(id)
    if (!node) return
    out.push({ node, level })
    if (open.has(id)) node.children.forEach((c) => walk(c, level + 1))
  }
  walk(p.root, 1)
  return out
}

/** Keyboard-navigable tree (WAI-ARIA tree pattern): Up/Down move, Right expands or steps in, Left collapses or steps out,
 *  Home/End jump, Enter or Space toggles a branch or opens a leaf's EDGAR filing. One tab stop; the rest is arrow keys. */
export function ProvenanceTree({ data }: { data: Provenance }) {
  const parentOf = useMemo(() => new Map(data.nodes.flatMap((n) => n.children.map((c) => [c, n.id] as const))), [data])
  const [open, setOpen] = useState<ReadonlySet<string>>(() => new Set(data.nodes.filter((n) => n.children.length).map((n) => n.id)))
  const [cur, setCur] = useState(data.root)
  const refs = useRef(new Map<string, HTMLElement>())
  const rows = visibleRows(data, open)
  const idx = Math.max(0, rows.findIndex((r) => r.node.id === cur))
  const go = (i: number) => { const r = rows[Math.min(rows.length - 1, Math.max(0, i))]; setCur(r.node.id); refs.current.get(r.node.id)?.focus() }
  const toggle = (id: string, on: boolean) => setOpen((s) => { const n = new Set(s); if (on) n.add(id); else n.delete(id); return n })

  const onKey = (e: KeyboardEvent) => {
    const n = rows[idx].node
    const branch = n.children.length > 0
    const keys: Record<string, () => void> = {
      ArrowDown: () => go(idx + 1), ArrowUp: () => go(idx - 1), Home: () => go(0), End: () => go(rows.length - 1),
      ArrowRight: () => (branch && !open.has(n.id) ? toggle(n.id, true) : branch ? go(idx + 1) : undefined),
      ArrowLeft: () => {
        if (branch && open.has(n.id)) return toggle(n.id, false)
        const p = parentOf.get(n.id)
        if (p) { setCur(p); refs.current.get(p)?.focus() }
      },
      Enter: () => (branch ? toggle(n.id, !open.has(n.id)) : n.source?.url ? void window.open(n.source.url, '_blank', 'noopener,noreferrer') : undefined),
    }
    keys[' '] = keys.Enter
    const act = keys[e.key]
    if (act) { e.preventDefault(); act() }
  }

  return (
    <div role="tree" aria-label="Where this value per share comes from" onKeyDown={onKey} className="flex flex-col text-sm">
      {rows.map(({ node: n, level }, i) => {
        const branch = n.children.length > 0, s = n.source
        const Chev = open.has(n.id) ? ChevronDown : ChevronRight
        return (
          <div key={n.id} role="treeitem" aria-level={level} aria-expanded={branch ? open.has(n.id) : undefined} aria-selected={n.id === cur}
            tabIndex={i === idx ? 0 : -1} ref={(el) => { if (el) refs.current.set(n.id, el); else refs.current.delete(n.id) }}
            onFocus={(e) => { if (e.target === e.currentTarget) setCur(n.id) }} onClick={() => { setCur(n.id); if (branch) toggle(n.id, !open.has(n.id)) }}
            style={{ paddingLeft: `${(level - 1) * 16 + 4}px` }}
            className="cursor-default border-b border-border py-1.5 pr-2 outline-ring focus-visible:outline-2 focus-visible:-outline-offset-2">
            <div className="flex items-baseline gap-1.5">
              {branch ? <Chev className="size-3.5 shrink-0 translate-y-0.5" aria-hidden="true" /> : <span className="size-3.5 shrink-0" />}
              <span className="min-w-0 flex-1">{n.label}</span>
              <strong className="tabular-nums">{show(n)}</strong>
            </div>
            {n.formula && <div className="ml-5 text-xs text-muted-foreground">{n.formula}</div>}
            {s && (
              <div className="ml-5 mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                <code>us-gaap:{s.tag}</code>
                <span>{s.form} filed {s.filed ?? '–'}{s.fy ? `, FY${s.fy}${s.fp && s.fp !== 'FY' ? ` ${s.fp}` : ''}` : ''}</span>
                {s.fallback && <Badge variant="warn" title="Not the preferred us-gaap concept for this line: the filer used a fallback tag">fallback tag</Badge>}
                {s.derived && <Badge variant="info" title={s.note ?? 'Computed from several facts'}>derived</Badge>}
                {s.url
                  ? <a href={s.url} target="_blank" rel="noopener noreferrer" tabIndex={-1} className="inline-flex items-center gap-1 text-primary" aria-label={`Open the SEC filing for ${n.label} (${s.accn}) in a new tab`}>EDGAR filing<ExternalLink className="size-3" aria-hidden="true" /></a>
                  : <span>no filing link</span>}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

function Body({ ticker }: { ticker: string }) {
  const q = useProvenance(ticker)
  if (q.isPending) return <Loading skeleton="tab">Tracing the value to its filings…</Loading>
  if (q.error) return <ComputeErrorAlert error={q.error} hasLast={false} onRetry={() => { void q.refetch() }} />
  return (
    <>
      <p className="m-0 text-xs text-muted-foreground">{q.data.basis} Arrow keys move through the tree; Enter on an input opens its SEC filing.</p>
      <ProvenanceTree data={q.data} />
    </>
  )
}

/** "Why this number": the value per share traced to the us-gaap tags and EDGAR filings behind it, in a right-hand drawer (#107). */
export function WhyDrawer({ ticker }: { ticker: string }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}><ListTree aria-hidden="true" />Why this number</Button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent className="co-theme !inset-y-0 !left-auto !right-0 !top-0 !bottom-auto h-dvh max-h-none w-[min(560px,100vw)] rounded-none border-l border-t-0">
          <div className="border-b border-border px-4 py-3 pr-14"><SheetTitle className="m-0 text-base font-semibold">Why this number</SheetTitle>
            <SheetDescription className="m-0 text-xs text-muted-foreground">{ticker} value per share, traced to SEC filings</SheetDescription></div>
          <div className="flex flex-col gap-2 overflow-y-auto p-3">{open && <Body ticker={ticker} />}</div>
        </SheetContent>
      </Sheet>
    </>
  )
}
