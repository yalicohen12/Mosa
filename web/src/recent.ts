const RECENT = 'recent-tickers'
export const recent = (): string[] => { try { return JSON.parse(localStorage.getItem(RECENT) ?? '[]') } catch { return [] } }
export const remember = (t: string) => { try { localStorage.setItem(RECENT, JSON.stringify([t, ...recent().filter((x) => x !== t)].slice(0, 8))) } catch { /* storage unavailable */ } }
