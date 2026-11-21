import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError, createScenario, deleteScenario, listScenarios, updateScenario } from '../api/client'
import type { Assumptions, RIAssumptions, SavedScenario } from '../api/types'
import { Button } from '@/components/ui/button'
import { Card, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { notify } from '../lib/notify'
import { Sub } from './Bits'

type A = Assumptions | RIAssumptions
const when = (iso: string) => new Date(iso).toLocaleDateString('en-US', { dateStyle: 'medium' })
const message = (e: unknown) => (e instanceof ApiError && e.status === 409 ? 'That name is already used for this company.' : e instanceof Error ? e.message : 'Something went wrong.')

/** Named assumption sets for one company: save the current inputs under a name, load, rename, update or delete them. */
export function SavedScenariosCard<T extends A>({ ticker, assumptions, onLoad }: { ticker: string; assumptions: T | null; onLoad: (a: T) => void }) {
  const qc = useQueryClient()
  const key = ['scenarios', ticker]
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(null)
  const list = useQuery({ queryKey: key, queryFn: ({ signal }) => listScenarios(ticker, signal), retry: false })
  const refresh = () => qc.invalidateQueries({ queryKey: key })

  const save = useMutation({
    mutationFn: (v: { name: string; a: T }) => createScenario(ticker, v.name, v.a),
    onSuccess: (s) => { setName(''); setError(null); void refresh(); void notify(`Saved scenario "${s.name}"`, { kind: 'success' }) },
    onError: (e) => setError(message(e)),
  })
  const update = useMutation({
    mutationFn: (v: { id: string; name?: string; assumptions?: T }) => updateScenario(v.id, { name: v.name, assumptions: v.assumptions }),
    onSuccess: (s, v) => {
      setRenaming(null); setError(null); void refresh()
      void notify(v.assumptions ? `Updated "${s.name}" to the current inputs` : `Renamed to "${s.name}"`, { kind: 'success' })
    },
    onError: (e) => setError(message(e)),
  })
  const remove = useMutation({
    mutationFn: (s: SavedScenario) => deleteScenario(s.id),
    onSuccess: (_, s) => { void refresh(); void notify(`Deleted "${s.name}"`) },
    onError: (e) => setError(message(e)),
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const n = name.trim()
    if (assumptions && n && !save.isPending) save.mutate({ name: n, a: assumptions })
  }
  const submitRename = (e: FormEvent) => {
    e.preventDefault()
    const n = renaming?.name.trim()
    if (renaming && n) update.mutate({ id: renaming.id, name: n })
  }
  const rows = list.data ?? []
  return (
    <Card aria-labelledby="scenarios-title">
      <CardTitle id="scenarios-title">Saved scenarios <Sub>your named sets of inputs</Sub></CardTitle>
      <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
        <label htmlFor="scenario-name" className="sr-only">Scenario name</label>
        <Input id="scenario-name" value={name} maxLength={80} placeholder="Name, e.g. my bull case" aria-invalid={!!error || undefined}
          aria-describedby={error ? 'scenario-error' : undefined} onChange={(e) => { setName(e.target.value); setError(null) }} className="max-w-64" />
        <Button type="submit" variant="outline" disabled={!assumptions || !name.trim() || save.isPending}>{save.isPending ? 'Saving…' : 'Save current inputs'}</Button>
      </form>
      {error && <p id="scenario-error" role="alert" className="mt-2 text-[.85rem] text-destructive">{error}</p>}
      {list.isError && <p className="mt-2 text-[.85rem] text-muted-foreground">Saved scenarios are unavailable right now.</p>}
      {rows.length > 0 ? (
        <ul className="mt-3 flex flex-col">
          {rows.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center gap-2 border-t border-border py-1.5 text-[.88rem]">
              {renaming?.id === s.id ? (
                <form onSubmit={submitRename} className="flex flex-1 items-center gap-2">
                  <label htmlFor={`rename-${s.id}`} className="sr-only">New name for {s.name}</label>
                  <Input id={`rename-${s.id}`} autoFocus value={renaming.name} maxLength={80} className="max-w-56"
                    onChange={(e) => setRenaming({ id: s.id, name: e.target.value })} onKeyDown={(e) => { if (e.key === 'Escape') setRenaming(null) }} />
                  <Button type="submit" size="sm" variant="outline" disabled={!renaming.name.trim() || update.isPending}>Rename</Button>
                  <Button type="button" size="sm" variant="ghost" onClick={() => setRenaming(null)}>Cancel</Button>
                </form>
              ) : (
                <>
                  <span className="min-w-0 flex-1 truncate font-medium">{s.name}</span>
                  <span className="text-muted-foreground">{when(s.updated_at)}</span>
                  <Button size="sm" variant="outline" onClick={() => { onLoad(s.assumptions as T); void notify(`Loaded "${s.name}"`) }}
                    aria-label={`Load ${s.name}`}>Load</Button>
                  <Button size="sm" variant="ghost" disabled={!assumptions || update.isPending} aria-label={`Update ${s.name} to the current inputs`}
                    onClick={() => assumptions && update.mutate({ id: s.id, assumptions })}>Update</Button>
                  <Button size="sm" variant="ghost" aria-label={`Rename ${s.name}`} onClick={() => setRenaming({ id: s.id, name: s.name })}>Rename</Button>
                  <Button size="sm" variant="ghost" aria-label={`Delete ${s.name}`} disabled={remove.isPending} onClick={() => remove.mutate(s)}>Delete</Button>
                </>
              )}
            </li>
          ))}
        </ul>
      ) : list.isSuccess && <p className="mt-2 text-[.85rem] text-muted-foreground">No saved scenarios yet. Name the current inputs to keep them.</p>}
    </Card>
  )
}
