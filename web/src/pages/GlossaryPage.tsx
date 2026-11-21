import { Link } from 'react-router-dom'
import { Footer } from '../components/Shell'
import { GLOSSARY, glossaryAnchor, TERM_IDS } from '../glossary'
import { useDocTitle } from '../hooks'

const byName = [...TERM_IDS].sort((x, y) => GLOSSARY[x].term.localeCompare(GLOSSARY[y].term))

/** Every term Mosa uses, in plain language; <Term> popovers link here (#56). */
export default function GlossaryPage() {
  useDocTitle('Glossary · Mosa')
  return (
    <>
      <main className="mx-auto max-w-[78ch] p-4 pt-8">
        <nav className="mb-2 flex gap-4"><Link className="text-primary" to="/">← Search</Link><Link className="text-primary" to="/methodology">Methodology</Link></nav>
        <h1 className="text-2xl font-semibold">Glossary</h1>
        <p className="mt-2 text-muted-foreground">What each term on a valuation page means, and why it changes the value.</p>
        <dl className="mt-6 space-y-5">
          {byName.map((id) => {
            const g = GLOSSARY[id]
            return (
              <div key={id} className="scroll-mt-4">
                <dt id={glossaryAnchor(id)} tabIndex={-1} className="font-semibold outline-ring focus-visible:outline-2">{g.term}</dt>
                <dd className="ml-0 mt-1 space-y-1 text-[.95rem] leading-relaxed">
                  <p className="m-0">{g.short}</p>
                  {'formula' in g && <p className="m-0 font-mono text-[.85rem]">{g.formula}</p>}
                  <p className="m-0 text-muted-foreground">Why it matters: {g.why}</p>
                </dd>
              </div>
            )
          })}
        </dl>
      </main>
      <Footer />
    </>
  )
}
