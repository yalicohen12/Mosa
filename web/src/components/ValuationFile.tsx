import { useMutation } from '@tanstack/react-query'
import { useId, useRef, useState, type ChangeEvent } from 'react'
import { Link } from 'react-router-dom'
import { exportExcel, exportValuationFile, importValuationFile, readValuationFile } from '../api/client'
import type { Assumptions, ImportedValuation, Model, RIAssumptions } from '../api/types'
import { download, fileName } from '../download'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { fmtUsd } from '../format'
import { notify } from '../lib/notify'
import { Sub } from './Bits'

type A = Assumptions | RIAssumptions
const isDcf = (a: A): a is Assumptions => !('roe_end' in a)
const day = (iso: string) => new Date(iso).toLocaleDateString('en-US', { dateStyle: 'medium' })

/** Export the current inputs as a portable .mosa.json file, or import one and compare what it said with today's data. */
export function ValuationFileCard<T extends A>({ ticker, model, assumptions, onLoad }: { ticker: string; model: Model; assumptions: T | null; onLoad: (a: T) => void }) {
  const inputId = useId()
  const input = useRef<HTMLInputElement>(null)
  const [problem, setProblem] = useState<{ text: string; other?: string } | null>(null)
  const [imported, setImported] = useState<ImportedValuation | null>(null)
  const fits = (a: A): a is T => (model === 'ri') === ('roe_end' in a)

  const exp = useMutation({
    mutationFn: (a: T) => exportValuationFile(ticker, a),
    onSuccess: (f) => { download(fileName(f), JSON.stringify(f, null, 2) + '\n'); void notify(`Exported ${fileName(f)}`, { kind: 'success' }) },
    onError: (e) => { void notify(`Export failed: ${e instanceof Error ? e.message : 'error'}`, { kind: 'error' }) },
  })
  const xlsx = useMutation({
    mutationFn: (a: Assumptions) => exportExcel(ticker, a),
    onSuccess: (r) => { download(r.name, r.blob); void notify(`Exported ${r.name}`, { kind: 'success' }) },
    onError: (e) => { void notify(`Excel export failed: ${e instanceof Error ? e.message : 'error'}`, { kind: 'error' }) },
  })
  const dcfInputs: Assumptions | null = assumptions && isDcf(assumptions) ? assumptions : null
  const imp = useMutation({
    mutationFn: importValuationFile,
    onSuccess: (r) => { setImported(r); setProblem(null) },
    onError: (e) => setProblem({ text: `Could not re-run this file: ${e instanceof Error ? e.message : 'error'}` }),
  })

  const choose = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = '' // choosing the same file again still fires
    if (!f) return
    setImported(null)
    const r = readValuationFile(await f.text())
    if ('error' in r) { setProblem({ text: r.error }); return }
    if (r.file.ticker.toUpperCase() !== ticker.toUpperCase()) {
      setProblem({ text: `This file is a ${r.file.ticker} valuation. Open ${r.file.ticker} and import it there.`, other: r.file.ticker })
      return
    }
    if (!fits(r.file.assumptions)) {
      setProblem({ text: `This file was made with the ${r.file.model === 'ri' ? 'residual-income' : 'DCF'} model, which this company doesn't use.` })
      return
    }
    setProblem(null)
    imp.mutate(r.file)
  }

  const use = () => {
    if (!imported || !fits(imported.file.assumptions)) return
    onLoad(imported.file.assumptions)
    void notify('Loaded the inputs from the file. Undo restores your previous inputs.', { kind: 'success' })
  }

  return (
    <Card aria-labelledby="vfile-title">
      <CardTitle id="vfile-title">Export and import <Sub>share or archive these inputs as .mosa.json{model === 'fcff' ? ', or model them in Excel' : ''}</Sub></CardTitle>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" disabled={!assumptions || exp.isPending} onClick={() => { if (assumptions) exp.mutate(assumptions) }}>
          {exp.isPending ? 'Exporting…' : 'Export .mosa.json'}
        </Button>
        {model === 'fcff' && (
          <Button variant="outline" disabled={!dcfInputs || xlsx.isPending} onClick={() => { if (dcfInputs) xlsx.mutate(dcfInputs) }}
            title="The DCF as a workbook whose formulas recompute when you change an input">
            {xlsx.isPending ? 'Building workbook…' : 'Export to Excel'}
          </Button>
        )}
        <label htmlFor={inputId} className="sr-only">Import a .mosa.json valuation file</label>
        <input id={inputId} ref={input} type="file" accept=".json,application/json" className="sr-only" onChange={(e) => { void choose(e) }} />
        <Button variant="outline" disabled={imp.isPending} onClick={() => input.current?.click()}>{imp.isPending ? 'Re-running…' : 'Import…'}</Button>
      </div>
      <p className="mt-2 text-[.82rem] text-muted-foreground">The file holds your assumptions and what they were worth when written. Importing re-runs them on today's data; the value in a file is never trusted.</p>
      {problem && (
        <p role="alert" className="mt-2 text-[.85rem] text-destructive">
          {problem.text} {problem.other && <Link className="underline" to={`/c/${encodeURIComponent(problem.other)}`}>Open {problem.other}</Link>}
        </p>
      )}
      {imported && <ImportResult r={imported} onUse={use} />}
    </Card>
  )
}

function ImportResult({ r, onUse }: { r: ImportedValuation; onUse: () => void }) {
  const f = r.file
  const delta = r.value_now - f.result.value_per_share
  return (
    <section aria-label="Imported valuation" className="mt-3 rounded-md border border-border p-3 text-[.88rem]" role="status">
      <p>
        Written {day(f.created_at)}: <strong className="tabular-nums">{fmtUsd(f.result.value_per_share)}</strong> per share
        {f.data.price != null && <> with the price at {fmtUsd(f.data.price)}</>}.
        {' '}On today's data: <strong className="tabular-nums">{fmtUsd(r.value_now)}</strong>
        {r.price_now != null && <> with the price at {fmtUsd(r.price_now)}</>}.
      </p>
      {r.data_changed ? (
        <p className="mt-1 text-muted-foreground">
          The data changed since the file was written ({f.data.version} → {r.data_version_now}), so the value moved by <span className="tabular-nums">{fmtUsd(delta)}</span>. The snapshot "What changed?" view can break that down if you save one.
        </p>
      ) : (
        <p className="mt-1 text-muted-foreground">Same data as when the file was written, so the value reproduces exactly.</p>
      )}
      {r.engine_changed && <p className="mt-1 text-muted-foreground">Written by a different Mosa version ({f.producer.engine_version}); model changes can also move the value.</p>}
      {f.note && <p className="mt-1">Note: {f.note}</p>}
      <Button className="mt-2" size="sm" variant="outline" onClick={onUse}>Use these inputs</Button>
    </section>
  )
}
