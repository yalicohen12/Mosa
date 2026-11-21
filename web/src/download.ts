import type { ValuationFile } from './api/types'

/** `AAPL-2026-11-21.mosa.json` */
export const fileName = (f: ValuationFile) => `${f.ticker}-${f.created_at.slice(0, 10)}.mosa.json`

/** Save text or a blob as a file through a temporary link; nothing leaves the browser. */
export function download(name: string, data: string | Blob, type = 'application/json') {
  const url = URL.createObjectURL(typeof data === 'string' ? new Blob([data], { type }) : data)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
