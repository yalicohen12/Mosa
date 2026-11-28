import { useMemo, useState, type ReactNode } from 'react'

export interface Col<T> { key: string; label: string; get: (r: T) => number | string | null; render?: (r: T) => ReactNode; right?: boolean }

/** A compact table whose header cells sort it; `onRow` makes rows clickable. Nulls sort last. */
export function SortTable<T>({ rows, cols, init, onRow, rowKey, rowClass, maxHeight = 360 }: {
  rows: T[]; cols: Col<T>[]; init: string; onRow?: (r: T) => void; rowKey: (r: T) => string; rowClass?: (r: T) => string; maxHeight?: number
}) {
  const [key, setKey] = useState(init), [desc, setDesc] = useState(true)
  const col = cols.find((c) => c.key === key) ?? cols[0]
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const x = col.get(a), y = col.get(b)
    if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1
    return (x < y ? -1 : x > y ? 1 : 0) * (desc ? -1 : 1)
  }), [rows, col, desc])
  return (
    <div className="overflow-auto rounded-md border" style={{ maxHeight }}>
      <table className="w-full text-[.82rem] tabular-nums">
        <thead className="sticky top-0 bg-card">
          <tr className="text-muted-foreground">
            {cols.map((c) => (
              <th key={c.key} scope="col" aria-sort={c.key === key ? (desc ? 'descending' : 'ascending') : 'none'} className={`whitespace-nowrap border-b px-2 py-1.5 font-normal ${c.right ? 'text-right' : 'text-left'}`}>
                <button className="hover:text-foreground" onClick={() => { if (c.key === key) setDesc(!desc); else { setKey(c.key); setDesc(true) } }}>{c.label}{c.key === key ? (desc ? ' ↓' : ' ↑') : ''}</button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr key={rowKey(r)} className={`border-b last:border-0 ${onRow ? 'cursor-pointer hover:bg-muted/50' : ''} ${rowClass?.(r) ?? ''}`} onClick={onRow && (() => onRow(r))}>
              {cols.map((c) => <td key={c.key} className={`whitespace-nowrap px-2 py-1 ${c.right ? 'text-right' : ''}`}>{c.render ? c.render(r) : (c.get(r) ?? '')}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
