import { Link } from 'react-router-dom'
import { Badge } from '@/components/ui/badge'
import { SearchCombobox } from '../components/SearchCombobox'
import { Footer } from '../components/Shell'
import { WatchlistPanel } from '../components/Watchlist'
import { useDocTitle } from '../hooks'
import { recent } from '../recent'

export default function SearchPage() {
  useDocTitle('Mosa · margin of safety')
  const rec = recent()
  return (
    <>
      <main className="mx-auto max-w-[820px] p-4 pt-[12vh]">
        <div className="mx-auto max-w-[560px]">
          <h1 className="text-2xl font-semibold">Mosa <small className="text-[.85em] font-normal text-muted-foreground">margin of safety</small></h1>
          <p className="mb-3 mt-1 text-[.85em] text-muted-foreground">Search a US-listed ticker or company name.</p>
          <SearchCombobox autoFocus idle={rec.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="text-[.85em] text-muted-foreground">Recent</span>
              {rec.map((t) => <Badge key={t} asChild variant="outline" className="px-3 py-1 text-[.85rem] no-underline"><Link to={`/c/${t}`}>{t}</Link></Badge>)}
            </div>
          )} />
        </div>
        <WatchlistPanel />
      </main>
      <Footer />
    </>
  )
}
