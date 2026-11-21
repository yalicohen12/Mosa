import { useQuality, useQualityPeers } from '../hooks'
import type { PeerRank, QualityComponent, QualityPeers, QualityReport, QualityScore } from '../api/types'
import { Badge, type BadgeVariant } from '@/components/ui/badge'
import { Card, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { fmtPct } from '../format'
import { num, peerSentence, scoreText } from '../quality'
import { ComputeErrorAlert } from './ErrorAlert'
import { Loading } from './Loading'
import { Sub } from './Bits'

type Zone = NonNullable<QualityScore['zone']>
/** Text first, colour second: every zone reads on its own without the badge colour. */
const ZONE: Record<Zone, { text: string; variant: BadgeVariant }> = {
  safe: { text: 'Safe zone', variant: 'ok' }, grey: { text: 'Grey zone', variant: 'warn' }, distress: { text: 'Distress zone', variant: 'critical' },
  unlikely_manipulator: { text: 'Unlikely manipulator', variant: 'ok' }, likely_manipulator: { text: 'Likely manipulator', variant: 'critical' },
  strong: { text: 'Strong', variant: 'ok' }, neutral: { text: 'Middle', variant: 'info' }, weak: { text: 'Weak', variant: 'critical' },
}



/** Earnings and balance-sheet quality (#105): a margin of safety on a distressed or manipulated balance sheet is illusory. */
export function QualityTab({ ticker }: { ticker: string }) {
  const q = useQuality(ticker)
  const peers = useQualityPeers(ticker)
  if (q.isPending) return <Loading skeleton="tab">Loading quality scores…</Loading>
  if (q.error) return <ComputeErrorAlert error={q.error} hasLast={false} onRetry={() => { void q.refetch() }} />
  return <Report r={q.data} peers={peers.data} />
}

function Report({ r, peers }: { r: QualityReport; peers?: QualityPeers }) {
  return (
    <div className="flex flex-col gap-3.5">
      <p className="text-sm text-muted-foreground">
        FY{r.fiscal_year} against FY{r.prior_fiscal_year}, from the same SEC filings the valuation uses. Screens, not verdicts: each score is a
        published model with known error rates.
      </p>
      {r.flags.length > 0 && <ul className="list-disc pl-5 text-sm text-warn">{r.flags.map((f) => <li key={f}>{f}</li>)}</ul>}
      <ScoreCard s={r.altman} valueFmt={(v) => num(v, 3)} peer={peers?.altman_z2 ?? null} peerLabel="Altman Z'' (book values)" peerDp={2} />
      <ScoreCard s={r.beneish} valueFmt={(v) => num(v, 3)} />
      <ScoreCard s={r.piotroski} valueFmt={(v) => (v == null ? '–' : v === 1 ? 'Yes' : 'No')} signals peer={peers?.piotroski ?? null} peerLabel="Piotroski F" peerDp={0} />
      {peers?.available && <p className="text-xs text-muted-foreground">{peers.note} Peers: SEC XBRL frames, latest fiscal year of each US operating filer{peers.as_of ? `, refreshed ${peers.as_of.slice(0, 10)}` : ''}.</p>}
      <Card>
        <CardTitle>Accrual checks</CardTitle>
        <ComponentTable rows={r.checks} valueFmt={(v) => (v == null ? '–' : fmtPct(v))} plain />
      </Card>
    </div>
  )
}

function ScoreCard({ s, valueFmt, signals = false, peer = null, peerLabel = '', peerDp = 2 }: { s: QualityScore; valueFmt: (v: number | null | undefined) => string; signals?: boolean; peer?: PeerRank | null; peerLabel?: string; peerDp?: number }) {
  const z = s.zone ? ZONE[s.zone] : null
  return (
    <Card aria-labelledby={`q-${s.name}`}>
      <div className="mb-2 flex flex-wrap items-baseline gap-3">
        <CardTitle id={`q-${s.name}`} className="mb-0">{s.name} <Sub>{s.variant}</Sub></CardTitle>
        <span className="font-mono text-2xl tabular-nums">{scoreText(s)}</span>
        {z && <Badge variant={z.variant}>{z.text}</Badge>}
        <span className="text-xs text-muted-foreground">{s.zone_rule}</span>
      </div>
      <p className="mb-2 text-sm">{s.note}</p>
      {peer && <p className="mb-2 text-sm">{peerSentence(peerLabel, peer, peerDp)}</p>}
      {s.missing.length > 0 && <p className="mb-2 text-sm text-warn">Not reported: {s.missing.join(', ')}</p>}
      <ComponentTable rows={s.components} valueFmt={valueFmt} signals={signals} />
      <p className="mt-2 text-xs text-muted-foreground">Source: {s.source}</p>
    </Card>
  )
}

function ComponentTable({ rows, valueFmt, signals = false, plain = false }: {
  rows: QualityComponent[]; valueFmt: (v: number | null | undefined) => string; signals?: boolean; plain?: boolean
}) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Component</TableHead>
          <TableHead className="text-left">Formula</TableHead>
          <TableHead className="text-right">{signals ? 'Passes' : 'Value'}</TableHead>
          {!plain && !signals && <TableHead className="text-right">Weight</TableHead>}
          {!plain && !signals && <TableHead className="text-right">Adds</TableHead>}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((c) => (
          <TableRow key={c.key}>
            <TableCell className="text-left">{c.label}{c.imputed && <Badge variant="warn" className="ml-2">set to neutral</Badge>}</TableCell>
            <TableCell className="text-left text-xs text-muted-foreground">{c.formula}</TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {c.value == null && c.missing.length ? <span className="text-warn">missing {c.missing.join(', ')}</span> : valueFmt(c.value)}
            </TableCell>
            {!plain && !signals && <TableCell className="text-right font-mono tabular-nums">{num(c.coefficient, 3)}</TableCell>}
            {!plain && !signals && <TableCell className="text-right font-mono tabular-nums">{num(c.contribution, 3)}</TableCell>}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
