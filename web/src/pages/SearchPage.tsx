import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Footer } from '../components/Shell'
import { useDocTitle, useTickerSearch } from '../hooks'
import { pickTicker } from '../search'
import { recent } from '../recent'

export default function SearchPage() {
  useDocTitle('Mosa · margin of safety')
  const [q, setQ] = useState('')
  const nav = useNavigate()
  const { data, isFetching, error, settled } = useTickerSearch(q)
  const rec = recent()
  return (
    <>
      <main className="search-page">
        <h1>Mosa <small>margin of safety</small></h1>
        <p className="muted">Search a US-listed ticker or company name.</p>
        <form onSubmit={(e) => { e.preventDefault(); const t = pickTicker(q, data, settled); if (t) nav(`/c/${t}`) }}>
          <input autoFocus type="search" aria-label="Search ticker or company" placeholder="AAPL, Apple…" value={q} onChange={(e) => setQ(e.target.value)} />
        </form>
        {error && <div className="banner critical" role="alert">Search failed: {error.message}</div>}
        {q.trim() && <ul className="hits" aria-busy={isFetching}>
          {data?.map((h) => <li key={h.ticker}><Link to={`/c/${h.ticker}`}><strong>{h.ticker}</strong> <span className="muted">{h.name}</span></Link></li>)}
          {data?.length === 0 && !isFetching && <li className="muted">No matches</li>}
        </ul>}
        {!q.trim() && rec.length > 0 && <div className="recent"><span className="muted">Recent</span>{rec.map((t) => <Link key={t} className="chip" to={`/c/${t}`}>{t}</Link>)}</div>}
      </main>
      <Footer />
    </>
  )
}
