import type { Calibration, JournalEntry, JournalEntryIn, RoicTree, AssumptionPatch, Assumptions, Company, PatchResult, QualityReport, FileMonteCarlo, ImportedValuation, ValuationFile, CompanyBaseRates, Financials, Provenance, ValueHistory, ValueBacktest, PortfolioBacktest, PortfolioToday, IcBacktest, Placebo, Sweep, TradeWalk, Model, RIAssumptions, RIValuation, MCConfig, MCResult, PeersPut, Relative, Rerun, SavedScenario, ScenarioSet, ScenarioWeights, SensitivityGrid, Snapshot, SensitivityRequest, TickerHit, ValuationResult, Watchlist, WatchRow, StressReport, QualityPeers } from './types'

import * as S from './gen/schemas'

const FIX = import.meta.env.VITE_USE_FIXTURES === '1'

/** Codes the API sends in every error body (app/api/errors.py). Status-based fallbacks cover older or proxy responses. */
const BY_STATUS: Record<number, string> = { 0: 'network_error', 400: 'bad_request', 404: 'not_found', 422: 'invalid_input', 500: 'internal', 502: 'upstream_unavailable', 503: 'upstream_unavailable', 504: 'upstream_unavailable' }
const INPUT_CODES = new Set(['validation_error', 'invalid_input'])

export interface ErrorBody { detail?: unknown; code?: string; message?: string; retryable?: boolean }

export class ApiError extends Error {
  status: number
  detail: unknown
  /** Machine-readable reason, e.g. ticker_not_found, no_financials, validation_error, edgar_unavailable. */
  code: string
  /** True when the same request may succeed later (upstream outage, server error, network); false for bad input or a missing company. */
  retryable: boolean
  constructor(status: number, detail: unknown, body: Omit<ErrorBody, 'detail'> = {}) {
    super(body.message ?? (typeof detail === 'string' ? detail : `HTTP ${status}`))
    this.status = status
    this.detail = detail
    this.code = body.code ?? BY_STATUS[status] ?? (status >= 500 ? 'internal' : 'error')
    this.retryable = body.retryable ?? (status === 0 || status >= 500)
  }
  /** The request was understood but the inputs were rejected (a 422 with field errors): the only case for "Input rejected". */
  get isInput(): boolean { return INPUT_CODES.has(this.code) || (this.status === 422 && Array.isArray(this.detail)) }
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

/** Any generated validator: parses an unknown JSON body into its type, or reports why it doesn't fit. */
interface Validator<T> {
  safeParse(data: unknown): { success: true; data: T } | { success: false; error: { issues: readonly { path: readonly PropertyKey[]; message: string }[] } }
}

/** Response bodies (and fixtures) are untrusted `unknown` until they pass the schema generated from the server's models
 *  (ADR 020). A mismatch is a contract bug, not bad input, so it surfaces as a non-retryable `invalid_response`. */
export function check<T>(schema: Validator<T>, body: unknown, what: string): T {
  const r = schema.safeParse(body)
  if (r.success) return r.data
  const first = r.error.issues[0]
  const where = first ? `${first.path.map(String).join('.') || '(root)'}: ${first.message}` : 'unknown mismatch'
  throw new ApiError(0, `Unexpected response from ${what} (${where})`, { code: 'invalid_response', retryable: false })
}

async function req<T>(path: string, schema: Validator<T>, init?: RequestInit): Promise<T> {
  let r: Response
  try {
    r = await fetch(path, init)
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e // cancelled by the caller, not a failure
    throw new ApiError(0, 'Network error: the Mosa server could not be reached', { code: 'network_error', retryable: true })
  }
  if (!r.ok) {
    let body: ErrorBody = {}
    try { body = (await r.json()) as ErrorBody } catch { /* non-JSON body (proxy page, empty 502) */ }
    throw new ApiError(r.status, body.detail ?? r.statusText, body)
  }
  let body: unknown
  try { body = await r.json() } catch { throw new ApiError(r.status, 'The server sent a response that is not JSON', { code: 'invalid_response', retryable: false }) }
  return check(schema, body, path.split('?')[0])
}
const post = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal,
})
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

export async function searchTickers(q: string, signal?: AbortSignal): Promise<TickerHit[]> {
  if (FIX) return [{ ticker: 'AAPL', name: 'Apple Inc.' }, { ticker: 'AMZN', name: 'Amazon.com Inc.' }, { ticker: 'MSFT', name: 'Microsoft Corp.' }, { ticker: 'JPM', name: 'JPMorgan Chase & Co.' }, { ticker: 'SOFI', name: 'SoFi Technologies, Inc.' }]
    .filter((t) => (t.ticker + t.name).toLowerCase().includes(q.toLowerCase()))
  return req(`/api/tickers/search?q=${encodeURIComponent(q)}`, S.searchResponse, { signal })
}

export async function getCompany(ticker: string, signal?: AbortSignal): Promise<Company> {
  if (FIX) {
    await sleep(400)
    if (ticker === 'REIT') return { status: 'unsupported', ticker, name: 'Example REIT', reason: 'REIT (use FFO-based models)' }
    if (ticker === 'NOPE') throw new ApiError(404, `Unknown ticker ${ticker}`, { code: 'ticker_not_found', retryable: false })
    if (ticker === 'SPY') throw new ApiError(404, 'no_financials: no financial statements', { code: 'no_financials', retryable: false })
    if (ticker === 'DOWN') throw new ApiError(503, 'edgar_unavailable: SEC EDGAR did not respond', { code: 'edgar_unavailable', retryable: true })
    if (ticker === 'JPM') return check(S.companyResponse, (await import('../fixtures/company-ri.json')).default, 'fixture company-ri.json')
    if (ticker === 'SOFI') return check(S.companyResponse, (await import('../fixtures/company-ri-sofi.json')).default, 'fixture company-ri-sofi.json')
    return check(S.companyResponse, { ...(await import('../fixtures/company.json')).default, ticker }, 'fixture company.json')
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}`, S.companyResponse, { signal })
}

/** Re-check SEC and prices for one company and rebuild it; resolves to the new company payload. */
export async function refreshCompany(ticker: string): Promise<Company> {
  if (FIX) {
    await sleep(600)
    const c = await getCompany(ticker)
    return c.status === 'ready' && c.data_version ? { ...c, data_version: { ...c.data_version, fundamentals_as_of: new Date().toISOString() } } : c
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/refresh`, S.refreshResponse, { method: 'POST' })
}

/** `reverse: false` skips the four reverse-DCF solves (used while a slider is being dragged, #62); `gradient: true` adds
 *  dV/dx per field and curvature for the discount-rate fields (#70, DCF only). */
export type ValuationOptions = { reverse?: boolean; gradient?: boolean }

export async function getValuation(ticker: string, assumptions: Assumptions, signal?: AbortSignal, opts: ValuationOptions = {}): Promise<ValuationResult> {
  if (FIX) {
    await sleep(120)
    if (assumptions.terminal_growth > assumptions.risk_free && assumptions.terminal_method === 'gordon')
      throw new ApiError(422, [{ loc: ['body', 'assumptions'], msg: 'terminal_growth must not exceed the risk-free rate' }])
    return check(S.ValuationResult, (await import('../fixtures/valuation.json')).default, 'fixture valuation.json')
  }
  const q = `reverse=${opts.reverse ?? true}${opts.gradient ? '&gradient=true' : ''}`
  return req(`/api/companies/${encodeURIComponent(ticker)}/valuation?${q}`, S.ValuationResult, post({ assumptions }, signal))
}

/** Value the company under the macro stress templates (#108): each is an AssumptionPatch applied to `assumptions`. */
export async function getStress(ticker: string, assumptions: Assumptions, signal?: AbortSignal): Promise<StressReport> {
  if (FIX) {
    await sleep(400)
    return check(S.stressResponse, { ...(await import('../fixtures/stress.json')).default, ticker }, 'fixture stress.json')
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/stress`, S.stressResponse, post({ assumptions }, signal))
}

/** Apply an AssumptionPatch on the server: the patched, clamped assumptions plus value before and after (DCF only). */
export async function patchAssumptions(ticker: string, assumptions: Assumptions, patch: AssumptionPatch, signal?: AbortSignal): Promise<PatchResult> {
  if (FIX) throw new ApiError(503, 'assumption patches need the API (not available with fixtures)', { code: 'fixtures_unsupported', retryable: false })
  return req(`/api/companies/${encodeURIComponent(ticker)}/patch`, S.PatchResult, post({ assumptions, patch }, signal))
}

export async function getRIValuation(ticker: string, assumptions: RIAssumptions, signal?: AbortSignal, opts: ValuationOptions = {}): Promise<RIValuation> {
  if (FIX) {
    await sleep(120)
    if (assumptions.terminal_growth > assumptions.risk_free || assumptions.cost_of_equity - assumptions.terminal_growth < 0.01)
      throw new ApiError(422, [{ loc: ['body', 'assumptions', 'terminal_growth'], msg: 'terminal_growth must be <= risk-free and at least 1pt below cost of equity' }])
    return check(S.RIResult, (await import('../fixtures/valuation-ri.json')).default, 'fixture valuation-ri.json')
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/valuation?reverse=${opts.reverse ?? true}`, S.RIResult, post({ assumptions }, signal))
}

export async function getSensitivity(ticker: string, body: SensitivityRequest, signal?: AbortSignal): Promise<SensitivityGrid> {
  if (FIX) {
    await sleep(150)
    if (body.model === 'ri') return check(S.SensitivityGrid, (await import('../fixtures/sensitivity-ri.json')).default, 'fixture sensitivity-ri.json')
    return check(S.SensitivityGrid, (await import('../fixtures/sensitivity.json')).default, 'fixture sensitivity.json')
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/sensitivity`, S.sensResponse, post(body, signal))
}

export async function getMCDefaults(ticker: string, assumptions: Assumptions | RIAssumptions, model: Model = 'fcff', signal?: AbortSignal): Promise<MCConfig> {
  if (FIX) {
    await sleep(100)
    if (model === 'ri') return check(S.MCConfig, (await import('../fixtures/mc-config-ri.json')).default, 'fixture mc-config-ri.json')
    return check(S.MCConfig, (await import('../fixtures/mc-config.json')).default, 'fixture mc-config.json')
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/montecarlo/defaults`, S.mcDefaultsResponse, post({ assumptions, ...(model === 'ri' && { model }) }, signal))
}

export async function runMC(ticker: string, body: { model?: Model; assumptions: Assumptions | RIAssumptions; config: MCConfig; n: number; seed: number; mixture?: { scenarios: ScenarioSet; weights: ScenarioWeights } }, signal?: AbortSignal): Promise<MCResult> {
  if (FIX) {
    await sleep(500)
    const r = check(S.MCResult, (await import(body.model === 'ri' ? '../fixtures/mc-result-ri.json' : '../fixtures/mc-result.json')).default, 'fixture mc-result.json')
    return { ...r, n: body.n, seed: body.seed, config: body.config, mixture: body.mixture ? { weights: body.mixture.weights, counts: { bear: Math.round(body.n * body.mixture.weights.bear), base: Math.round(body.n * body.mixture.weights.base), bull: body.n - Math.round(body.n * body.mixture.weights.bear) - Math.round(body.n * body.mixture.weights.base) } } : null }
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/montecarlo`, S.mcResponse, post(body, signal))
}

/** With `assumptions` (the user's live DCF or RI inputs) the DCF side of the blend is valued from them (POST, #10);
 *  without, the server uses the default scenarios (GET). */
export async function getRelative(ticker: string, dcfWeight: number, signal?: AbortSignal, assumptions?: Assumptions | RIAssumptions | null): Promise<Relative> {
  if (FIX) {
    await sleep(600)
    if (ticker === 'JPM' || ticker === 'SOFI') return check(S.relativeViewResponse, { ...(await import('../fixtures/relative-ri.json')).default, ticker }, 'fixture relative-ri.json')
    return check(S.relativeViewResponse, { ...(await import('../fixtures/relative.json')).default, ticker }, 'fixture relative.json')
  }
  if (assumptions) return req(`/api/companies/${encodeURIComponent(ticker)}/relative`, S.relativeLiveResponse, post({ assumptions, dcf_weight: dcfWeight }, signal))
  return req(`/api/companies/${encodeURIComponent(ticker)}/relative?dcf_weight=${dcfWeight}`, S.relativeViewResponse, { signal })
}

export async function putPeers(ticker: string, tickers: string[] | null): Promise<PeersPut> {
  if (FIX) { await sleep(800); return { source: tickers?.length ? 'custom' : 'default', override: tickers?.length ? tickers : null } }
  return req(`/api/companies/${encodeURIComponent(ticker)}/peers`, S.putPeersResponse, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tickers }),
  })
}

const fixtureSnapshots: Snapshot[] = []

export async function listSnapshots(ticker: string, signal?: AbortSignal): Promise<Snapshot[]> {
  if (FIX) { await sleep(150); return fixtureSnapshots.filter((s) => s.ticker === ticker) }
  return req(`/api/companies/${encodeURIComponent(ticker)}/snapshots?limit=20`, S.listSnapshotsResponse, { signal })
}

/** The server recomputes the value from the assumptions; the client never sends a value. */
export async function createSnapshot(ticker: string, assumptions: Assumptions | RIAssumptions, label?: string): Promise<Snapshot> {
  if (FIX) {
    await sleep(300)
    const s: Snapshot = { id: String(fixtureSnapshots.length + 1), ticker, kind: 'manual', label: label || null, note: null, assumptions,
      data_version: 'fixture', engine_version: 'dev', price: 180, price_as_of: '2026-11-20', value_per_share: 200, created_at: new Date().toISOString() }
    fixtureSnapshots.unshift(s)
    return s
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/snapshots`, S.createSnapshotResponse, post({ assumptions, ...(label && { label }) }))
}

/** Re-run a snapshot's assumptions on today's data and attribute the change. */
export async function rerunSnapshot(id: string): Promise<Rerun> {
  if (FIX) {
    await sleep(250)
    const s = fixtureSnapshots.find((x) => x.id === id)
    if (!s) throw new ApiError(404, 'snapshot not found')
    const now = s.value_per_share * 1.08
    const step = (group: string, label: string, from: number, to: number) => ({ group, label, value_before: from, value_after: to, delta: to - from })
    const a = s.value_per_share, b = a + (now - a) * 0.7, c = b + (now - a) * 0.2
    return { snapshot_id: id, ticker: s.ticker, created_at: s.created_at,
      then: { value_per_share: a, price: s.price, price_as_of: s.price_as_of, data_version: s.data_version, margin_of_safety: s.price ? 1 - s.price / a : null },
      now: { value_per_share: now, price: 190, price_as_of: '2026-11-21', data_version: 'fixture', margin_of_safety: 1 - 190 / now },
      steps: [step('fundamentals', 'Revenue base (new filings)', a, b), step('net_debt', 'Debt, leases and cash', b, c), step('shares', 'Share count', c, now)],
      mos_value_effect: s.price ? (1 - s.price / now) - (1 - s.price / a) : null, mos_price_effect: s.price ? (1 - 190 / now) - (1 - s.price / now) : null,
      defaults_value_now: now * 0.97, notes: [] }
  }
  return req(`/api/snapshots/${encodeURIComponent(id)}/rerun`, S.rerunSnapshotResponse, { method: 'POST' })
}

// ---- portable valuation files (mosa.valuation/1, #23) ----
const FILE_FORMAT = 'mosa.valuation/1'

/** Write the current assumptions as a .mosa.json document; the server recomputes the value in it. */
export async function exportValuationFile(ticker: string, assumptions: Assumptions | RIAssumptions, montecarlo?: FileMonteCarlo): Promise<ValuationFile> {
  if (FIX) {
    await sleep(150)
    return { format: FILE_FORMAT, ticker, created_at: new Date().toISOString(), model: 'roe_end' in assumptions ? 'ri' : 'dcf', assumptions,
      montecarlo: montecarlo ?? null, data: { version: 'fixture', price: 180, price_as_of: '2026-11-20' },
      result: { value_per_share: 200, margin_of_safety: 0.1 }, producer: { app: 'mosa', engine_version: 'dev', assumptions_version: 1 }, note: null }
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/valuation-file`, S.exportValuationFileResponse, post({ assumptions, ...(montecarlo && { montecarlo }) }))
}

/** Parse a chosen file locally: the valuation file, or why it isn't one, in words. Nothing is sent for a bad file. */
export function readValuationFile(text: string): { file: ValuationFile } | { error: string } {
  let data: unknown
  try { data = JSON.parse(text) } catch { return { error: 'This file is not JSON. Choose a .mosa.json file exported from Mosa.' } }
  const format = typeof data === 'object' && data !== null && 'format' in data ? (data as { format: unknown }).format : undefined
  if (format !== FILE_FORMAT) {
    return { error: typeof format === 'string' && format.startsWith('mosa.valuation/')
      ? `This file uses ${format}, which this version of Mosa can't read (it reads ${FILE_FORMAT}).`
      : `This is not a Mosa valuation file (no "format": "${FILE_FORMAT}").` }
  }
  const r = S.MosaValuationFile.safeParse(data)
  if (r.success) return { file: r.data }
  const first = r.error.issues[0]
  return { error: `The file is damaged or was edited by hand: ${first ? `${first.path.map(String).join('.') || '(root)'}: ${first.message}` : 'invalid'}` }
}

/** Re-run a file's assumptions on today's data (the file's own value is reported, never trusted). */
export async function importValuationFile(file: ValuationFile): Promise<ImportedValuation> {
  if (FIX) {
    await sleep(200)
    const same = file.data.version === 'fixture'
    const now = same ? file.result.value_per_share : file.result.value_per_share * 1.05
    return { file, value_now: now, price_now: 180, price_as_of_now: '2026-11-20', data_version_now: 'fixture', margin_of_safety_now: 1 - 180 / now,
      data_changed: !same, engine_changed: file.producer.engine_version !== 'dev' }
  }
  return req('/api/valuation-file/import', S.importValuationFileResponse, post(file))
}

/** The DCF for these assumptions as an Excel workbook with live formulas (binary, so it bypasses the JSON validators). */
export async function exportExcel(ticker: string, assumptions: Assumptions): Promise<{ name: string; blob: Blob }> {
  const fallback = `${ticker}-${new Date().toISOString().slice(0, 10)}-dcf.xlsx`
  if (FIX) { await sleep(150); return { name: fallback, blob: new Blob(['fixture'], { type: 'application/octet-stream' }) } }
  let r: Response
  try {
    r = await fetch(`/api/companies/${encodeURIComponent(ticker)}/export.xlsx`, post({ assumptions }))
  } catch {
    throw new ApiError(0, 'Network error: the Mosa server could not be reached', { code: 'network_error', retryable: true })
  }
  if (!r.ok) {
    let body: ErrorBody = {}
    try { body = (await r.json()) as ErrorBody } catch { /* non-JSON error page */ }
    throw new ApiError(r.status, body.detail ?? r.statusText, body)
  }
  const m = /filename="([^"]+)"/.exec(r.headers.get('content-disposition') ?? '')
  return { name: m?.[1] ?? fallback, blob: await r.blob() }
}

// ---- watchlist (one list per install) ----
const fixtureWatch: WatchRow[] = []

export async function getWatchlist(signal?: AbortSignal): Promise<Watchlist> {
  if (FIX) { await sleep(150); return { rows: [...fixtureWatch], theses: 0, kept_current: 0 } }
  return req('/api/watchlist', S.getWatchlistResponse, { signal })
}

/** Idempotent: adding a watched ticker returns its row unchanged. */
export async function watch(ticker: string): Promise<WatchRow> {
  if (FIX) {
    await sleep(150)
    const have = fixtureWatch.find((r) => r.ticker === ticker)
    if (have) return have
    const r: WatchRow = { ticker, name: null, price: 180, value: 200, margin_of_safety: 0.1, latest_filing: '2026-10-31', seen_filing: '2026-10-31',
      new_filing: false, added_at: new Date().toISOString(), last_snapshot_at: null, last_snapshot_value: null, error: null, red_flags: [] }
    fixtureWatch.push(r)
    return r
  }
  return req(`/api/watchlist/${encodeURIComponent(ticker)}`, S.addToWatchlistResponse, { method: 'PUT' })
}

/** Removing a ticker that is not watched is not an error. */
export async function unwatch(ticker: string): Promise<void> {
  if (FIX) { await sleep(100); const i = fixtureWatch.findIndex((r) => r.ticker === ticker); if (i >= 0) fixtureWatch.splice(i, 1); return }
  const r = await fetch(`/api/watchlist/${encodeURIComponent(ticker)}`, { method: 'DELETE' })
  if (!r.ok && r.status !== 404) throw new ApiError(r.status, r.statusText)
}

export async function markSeen(ticker: string): Promise<WatchRow> {
  if (FIX) {
    await sleep(100)
    const r = fixtureWatch.find((x) => x.ticker === ticker)
    if (!r) throw new ApiError(404, 'not on the watchlist')
    Object.assign(r, { seen_filing: r.latest_filing, new_filing: false })
    return r
  }
  return req(`/api/watchlist/${encodeURIComponent(ticker)}/seen`, S.markWatchlistSeenResponse, { method: 'POST' })
}

// ---- named scenarios (saved assumption sets) ----
const fixtureScenarios: SavedScenario[] = []
const sid = () => Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('')
const dupMsg = (name: string) => `a scenario named '${name}' already exists for this company`

export async function listScenarios(ticker: string, signal?: AbortSignal): Promise<SavedScenario[]> {
  if (FIX) { await sleep(120); return fixtureScenarios.filter((s) => s.ticker === ticker) }
  return req(`/api/companies/${encodeURIComponent(ticker)}/scenarios`, S.listScenariosResponse, { signal })
}

/** Throws ApiError with status 409 when the name is already used for this company. */
export async function createScenario(ticker: string, name: string, assumptions: Assumptions | RIAssumptions): Promise<SavedScenario> {
  if (FIX) {
    await sleep(200)
    if (fixtureScenarios.some((s) => s.ticker === ticker && s.name === name)) throw new ApiError(409, dupMsg(name))
    const now = new Date().toISOString()
    const s: SavedScenario = { id: sid(), ticker, name, assumptions, created_at: now, updated_at: now }
    fixtureScenarios.unshift(s)
    return s
  }
  return req(`/api/companies/${encodeURIComponent(ticker)}/scenarios`, S.createScenarioResponse, post({ name, assumptions }))
}

export async function updateScenario(id: string, patch: { name?: string; assumptions?: Assumptions | RIAssumptions }): Promise<SavedScenario> {
  if (FIX) {
    await sleep(150)
    const s = fixtureScenarios.find((x) => x.id === id)
    if (!s) throw new ApiError(404, 'scenario not found')
    if (patch.name && fixtureScenarios.some((x) => x.id !== id && x.ticker === s.ticker && x.name === patch.name)) throw new ApiError(409, dupMsg(patch.name))
    Object.assign(s, patch, { updated_at: new Date().toISOString() })
    return { ...s }
  }
  return req(`/api/scenarios/${encodeURIComponent(id)}`, S.updateScenarioResponse, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch) })
}

/** Deleting an already-deleted scenario is not an error. */
export async function deleteScenario(id: string): Promise<void> {
  if (FIX) {
    await sleep(100)
    const i = fixtureScenarios.findIndex((x) => x.id === id)
    if (i >= 0) fixtureScenarios.splice(i, 1)
    return
  }
  const r = await fetch(`/api/scenarios/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!r.ok && r.status !== 404) throw new ApiError(r.status, r.statusText)
}

export async function getBaseRates(ticker: string, signal?: AbortSignal): Promise<CompanyBaseRates> {
  if (FIX) return check(S.CompanyBaseRatesOut, (await import('../fixtures/baserates.json')).default, 'fixture baserates.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/baserates`, S.companyBaseratesResponse, { signal })
}

export async function getFinancials(ticker: string, signal?: AbortSignal): Promise<Financials> {
  if (FIX) return check(S.FinancialsOut, { ...(await import('../fixtures/financials.json')).default, ticker }, 'fixture financials.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/financials`, S.financialsResponse, { signal })
}

export async function getValueHistory(ticker: string, signal?: AbortSignal): Promise<ValueHistory> {
  if (FIX) return check(S.ValueHistoryOut, { ...(await import('../fixtures/value-history.json')).default, ticker }, 'fixture value-history.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/value-history`, S.valueHistoryResponse, { signal })
}

export async function getProvenance(ticker: string, signal?: AbortSignal): Promise<Provenance> {
  if (FIX) return check(S.Provenance, { ...(await import('../fixtures/provenance.json')).default, ticker }, 'fixture provenance.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/provenance`, S.provenanceResponse, { signal })
}

export async function getQuality(ticker: string, signal?: AbortSignal): Promise<QualityReport> {
  if (FIX) return check(S.QualityReport, { ...(await import('../fixtures/quality.json')).default, ticker }, 'fixture quality.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/quality`, S.qualityResponse, { signal })
}

export async function getQualityPeers(ticker: string, signal?: AbortSignal): Promise<QualityPeers> {
  if (FIX) return { available: false, reason: 'universe_not_built', as_of: null, altman_z2: null, piotroski: null, note: '' }
  return req(`/api/companies/${encodeURIComponent(ticker)}/quality/peers`, S.qualityPeersResponse, { signal })
}

export async function getRoic(ticker: string, signal?: AbortSignal): Promise<RoicTree> {
  if (FIX) return check(S.RoicTree, { ...(await import('../fixtures/roic.json')).default, ticker }, 'fixture roic.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/roic`, S.roicResponse, { signal })
}

// ---- settings: verdict thresholds on margin of safety (#112) ----
type Th = S.VerdictThresholds
const DEFAULT_TH: Th = { mos_undervalued: 0.2, mos_overvalued: -0.2 }
let fixtureTh: Th | null = null
const thOut = (t: Th | null): S.VerdictThresholdsOut => ({
  ...(t ?? DEFAULT_TH), is_default: t == null, default_mos_undervalued: DEFAULT_TH.mos_undervalued, default_mos_overvalued: DEFAULT_TH.mos_overvalued,
})
const jsonInit = (method: string, body: unknown): RequestInit => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function getVerdictThresholds(signal?: AbortSignal): Promise<S.VerdictThresholdsOut> {
  if (FIX) return thOut(fixtureTh)
  return req('/api/settings/verdict', S.getVerdictThresholdsResponse, { signal })
}

/** Throws ApiError 422 when undervalued is not above overvalued or a value is outside ±90%. */
export async function putVerdictThresholds(t: Th): Promise<S.VerdictThresholdsOut> {
  if (FIX) {
    const bad = !(t.mos_undervalued > t.mos_overvalued) || t.mos_undervalued < 0 || t.mos_undervalued > 0.9 || t.mos_overvalued > 0 || t.mos_overvalued < -0.9
    if (bad) throw new ApiError(422, [{ loc: ['body'], msg: 'thresholds out of range or not ordered' }], { code: 'validation_error' })
    const isDefault = t.mos_undervalued === DEFAULT_TH.mos_undervalued && t.mos_overvalued === DEFAULT_TH.mos_overvalued
    fixtureTh = isDefault ? null : t
    return thOut(fixtureTh)
  }
  return req('/api/settings/verdict', S.putVerdictThresholdsResponse, jsonInit('PUT', t))
}

export async function resetVerdictThresholds(): Promise<S.VerdictThresholdsOut> {
  if (FIX) { fixtureTh = null; return thOut(null) }
  return req('/api/settings/verdict', S.resetVerdictThresholdsResponse, { method: 'DELETE' })
}

// ---- decision journal (#116) ----
const fixtureJournal: JournalEntry[] = []

export async function listJournal(ticker?: string, signal?: AbortSignal): Promise<JournalEntry[]> {
  if (FIX) return fixtureJournal.filter((e) => !ticker || e.ticker === ticker)
  return req(`/api/journal${ticker ? `?ticker=${encodeURIComponent(ticker)}` : ''}`, S.listJournalResponse, { signal })
}

/** Throws ApiError 422 for a past review date, a probability outside 0..1 or an incomplete P10-P90 band. */
export async function createJournalEntry(e: JournalEntryIn): Promise<JournalEntry> {
  if (FIX) {
    const r: JournalEntry = { id: sid(), ticker: e.ticker.toUpperCase(), thesis: e.thesis, probability: e.probability, review_date: e.review_date,
      price_at_entry: 180, value_at_entry: e.value ?? null, mc_p10: e.mc_p10 ?? null, mc_p90: e.mc_p90 ?? null, outcome: null, resolved_at: null,
      price_at_review: null, band_hit: null, created_at: new Date().toISOString() }
    fixtureJournal.unshift(r)
    return r
  }
  return req('/api/journal', S.createJournalEntryResponse, post(e))
}

export async function resolveJournalEntry(id: string, outcome: boolean | null): Promise<JournalEntry> {
  if (FIX) {
    const r = fixtureJournal.find((x) => x.id === id)
    if (!r) throw new ApiError(404, 'no such entry')
    Object.assign(r, { outcome, resolved_at: outcome == null ? null : new Date().toISOString() })
    return r
  }
  return req(`/api/journal/${encodeURIComponent(id)}/outcome`, S.resolveJournalEntryResponse, jsonInit('PUT', { outcome }))
}

export async function deleteJournalEntry(id: string): Promise<void> {
  if (FIX) { const i = fixtureJournal.findIndex((x) => x.id === id); if (i >= 0) fixtureJournal.splice(i, 1); return }
  const r = await fetch(`/api/journal/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!r.ok && r.status !== 404) throw new ApiError(r.status, r.statusText)
}

export async function getCalibration(signal?: AbortSignal): Promise<Calibration> {
  if (FIX) {
    const pairs = fixtureJournal.filter((e) => e.outcome != null)
    return { resolved: pairs.length, needed: 5, ready: false, brier: null, brier_baseline: 0.25, bins: [], band_reviews: 0, band_hit_rate: null,
      band_expected: 0.8, widen_bands: false, message: `Resolve ${Math.max(0, 5 - pairs.length)} more theses to see your calibration.` }
  }
  return req('/api/journal/calibration', S.journalCalibrationResponse, { signal })
}

export async function getValueBacktest(ticker: string, buy: number, sell: number, signal?: AbortSignal): Promise<ValueBacktest> {
  if (FIX) return check(S.ValueBacktestOut, { ...(await import('../fixtures/value-backtest.json')).default, ticker }, 'fixture value-backtest.json')
  return req(`/api/companies/${encodeURIComponent(ticker)}/value-backtest?buy_below=${buy}&sell_above=${sell}`, S.valueBacktestResponse, { signal })
}

export type Scope = 'all' | 'sp500' | 'nasdaq100' | 'both'
export type Universe = 'unfiltered' | 'filtered' | 'preregistered' | 'sp500_all'
export interface PortfolioParams { tickers: string; scope: Scope; universe: Universe; invert: boolean; slots: number; buy: number; sell: number; conviction: number; sectorCap: number | null; cost: number; maxDrift: number | null; pitMembers?: boolean }
const portfolioQuery = (p: PortfolioParams) => {
  const q = new URLSearchParams({ slots: String(p.slots), buy_below: String(p.buy), sell_above: String(p.sell), w_conviction: String(p.conviction) })
  if (p.tickers.trim()) q.set('tickers', p.tickers.replace(/\s+/g, ''))
  else if (p.scope !== 'all') q.set('scope', p.scope)
  if (p.universe !== 'unfiltered') q.set('universe', p.universe)
  if (p.sectorCap) q.set('sector_cap', String(p.sectorCap))
  if (p.invert) q.set('invert', 'true')
  if (p.cost) q.set('cost', String(p.cost))
  if (p.maxDrift != null) q.set('max_drift', String(p.maxDrift))
  if (p.pitMembers && !p.tickers.trim()) q.set('pit_members', 'true')
  return q
}

export async function getPortfolioBacktest(p: PortfolioParams, signal?: AbortSignal): Promise<PortfolioBacktest> {
  if (FIX) return check(S.PortfolioBacktestOut, (await import('../fixtures/portfolio-backtest.json')).default, 'fixture portfolio-backtest.json')
  return req(`/api/portfolio-backtest?${portfolioQuery(p)}`, S.portfolioBacktestResponse, { signal })
}

export async function getIcBacktest(p: Pick<PortfolioParams, 'tickers' | 'scope' | 'universe' | 'pitMembers'>, signal?: AbortSignal): Promise<IcBacktest> {
  if (FIX) return check(S.IcBacktestOut, (await import('../fixtures/ic-backtest.json')).default, 'fixture ic-backtest.json')
  const q = new URLSearchParams()
  if (p.tickers.trim()) q.set('tickers', p.tickers.replace(/\s+/g, ''))
  else if (p.scope !== 'all') q.set('scope', p.scope)
  if (p.universe !== 'unfiltered') q.set('universe', p.universe)
  if (p.pitMembers && !p.tickers.trim()) q.set('pit_members', 'true')
  return req(`/api/ic-backtest?${q}`, S.icBacktestResponse, { signal })
}

export async function getPortfolioToday(p: PortfolioParams, signal?: AbortSignal): Promise<PortfolioToday> {
  if (FIX) return check(S.TodayOut, (await import('../fixtures/portfolio-today.json')).default, 'fixture portfolio-today.json')
  return req(`/api/portfolio/today?${portfolioQuery(p)}`, S.portfolioTodayResponse, { signal })
}

export async function getSweep(p: PortfolioParams, years: number, signal?: AbortSignal): Promise<Sweep | null> {
  if (FIX) return null
  const q = new URLSearchParams({ years: String(years) })
  if (p.tickers.trim()) q.set('tickers', p.tickers.replace(/\s+/g, ''))
  else if (p.scope !== 'all') q.set('scope', p.scope)
  if (p.universe !== 'unfiltered') q.set('universe', p.universe)
  if (p.sectorCap) q.set('sector_cap', String(p.sectorCap))
  if (p.invert) q.set('invert', 'true')
  if (p.cost) q.set('cost', String(p.cost))
  if (p.maxDrift != null) q.set('max_drift', String(p.maxDrift))
  if (p.pitMembers && !p.tickers.trim()) q.set('pit_members', 'true')
  return req(`/api/portfolio-backtest/sweep?${q}`, S.sweepResponse, { signal })
}

/** A shuffled signal on the same companies: is the rule's result more than luck of the pick? */
export async function getPlacebo(p: PortfolioParams, years: number, signal?: AbortSignal): Promise<Placebo | null> {
  if (FIX) return check(S.PlaceboOut, (await import('../fixtures/portfolio-placebo.json')).default, 'fixture portfolio-placebo.json')
  return req(`/api/portfolio-backtest/placebo?years=${years}&${portfolioQuery(p)}`, S.placeboResponse, { signal })
}

export async function getTradeWalk(ticker: string, years: number, signal?: AbortSignal): Promise<TradeWalk> {
  if (FIX) return { ticker, points: [] }
  return req(`/api/portfolio-backtest/walk/${encodeURIComponent(ticker)}?years=${years}`, S.walkResponse, { signal })
}
