import type { Assumptions, Company, MCConfig, MCResult, PeersPut, Relative, SensitivityGrid, SensitivityRequest, TickerHit, ValuationResult } from './types'

const FIX = import.meta.env.VITE_USE_FIXTURES === '1'

export class ApiError extends Error {
  status: number
  detail: unknown
  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`)
    this.status = status
    this.detail = detail
  }
  /** pydantic 422 detail -> {field: msg}; entries not tied to one field go under "_" */
  fieldErrors(): Record<string, string> {
    const out: Record<string, string> = {}
    if (!Array.isArray(this.detail)) return { _: this.message }
    for (const d of this.detail as { loc?: (string | number)[]; msg?: string }[]) {
      const loc = (d.loc ?? []).filter((x): x is string => typeof x === 'string')
      const key = loc.length && loc[loc.length - 1] !== 'assumptions' && loc[loc.length - 1] !== 'body' ? loc[loc.length - 1] : '_'
      out[key] = out[key] ? `${out[key]}; ${d.msg}` : (d.msg ?? 'invalid')
    }
    return out
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init)
  if (!r.ok) {
    let detail: unknown = r.statusText
    try { detail = (await r.json()).detail ?? detail } catch { /* non-JSON body */ }
    throw new ApiError(r.status, detail)
  }
  return r.json()
}
const post = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
})
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

export async function searchTickers(q: string, signal?: AbortSignal): Promise<TickerHit[]> {
  if (FIX) return [{ ticker: 'AAPL', name: 'Apple Inc.' }, { ticker: 'AMZN', name: 'Amazon.com Inc.' }, { ticker: 'MSFT', name: 'Microsoft Corp.' }]
    .filter((t) => (t.ticker + t.name).toLowerCase().includes(q.toLowerCase()))
  return req(`/api/tickers/search?q=${encodeURIComponent(q)}`, { signal })
}

export async function getCompany(ticker: string, signal?: AbortSignal): Promise<Company> {
  if (FIX) {
    await sleep(400)
    if (ticker === 'REIT') return { status: 'unsupported', ticker, name: 'Example REIT', reason: 'REIT (use FFO-based models)' }
    if (ticker === 'NOPE') throw new ApiError(404, `Unknown ticker ${ticker}`)
    return { ...((await import('../fixtures/company.json')).default as unknown as Company), ticker } as Company
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}`, { signal })
}

export async function getValuation(ticker: string, assumptions: Assumptions, signal?: AbortSignal): Promise<ValuationResult> {
  if (FIX) {
    await sleep(120)
    if (assumptions.terminal_growth > assumptions.risk_free && assumptions.terminal_method === 'gordon')
      throw new ApiError(422, [{ loc: ['body', 'assumptions'], msg: 'terminal_growth must not exceed the risk-free rate' }])
    return (await import('../fixtures/valuation.json')).default as unknown as ValuationResult
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/valuation?reverse=true`, post({ assumptions }, signal))
}

export async function getSensitivity(ticker: string, body: SensitivityRequest, signal?: AbortSignal): Promise<SensitivityGrid> {
  if (FIX) {
    await sleep(150)
    return (await import('../fixtures/sensitivity.json')).default as unknown as SensitivityGrid
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/sensitivity`, post(body, signal))
}

export async function getMCDefaults(ticker: string, assumptions: Assumptions, signal?: AbortSignal): Promise<MCConfig> {
  if (FIX) {
    await sleep(100)
    return (await import('../fixtures/mc-config.json')).default as unknown as MCConfig
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/montecarlo/defaults`, post({ assumptions }, signal))
}

export async function runMC(ticker: string, body: { assumptions: Assumptions; config: MCConfig; n: number; seed: number }, signal?: AbortSignal): Promise<MCResult> {
  if (FIX) {
    await sleep(500)
    const r = (await import('../fixtures/mc-result.json')).default as unknown as MCResult
    return { ...r, n: body.n, seed: body.seed, config: body.config }
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/montecarlo`, post(body, signal))
}

export async function getRelative(ticker: string, dcfWeight: number, signal?: AbortSignal): Promise<Relative> {
  if (FIX) {
    await sleep(600)
    return { ...((await import('../fixtures/relative.json')).default as unknown as Relative), ticker } as Relative
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/relative?dcf_weight=${dcfWeight}`, { signal })
}

export async function putPeers(ticker: string, tickers: string[] | null): Promise<PeersPut> {
  if (FIX) { await sleep(800); return { source: tickers?.length ? 'custom' : 'default', override: tickers?.length ? tickers : null } }
  return req(`/api/companies/${encodeURIComponent(ticker)}/peers`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tickers }),
  })
}
