import type { ReactNode } from 'react'
import { Link, useInRouterContext } from 'react-router-dom'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { cn } from '@/lib/utils'
import { GLOSSARY, glossaryAnchor, type TermId } from '../glossary'

/** Definition body shared by <Term> and the field info popover. */
export function TermBody({ id, live, source }: { id: TermId; live?: ReactNode; source?: string }) {
  const routed = useInRouterContext()
  const g = GLOSSARY[id]
  const href = `/glossary#${glossaryAnchor(id)}`
  return (
    <div className="space-y-1.5">
      <p className="m-0 font-semibold">{g.term}</p>
      <p className="m-0">{g.short}</p>
      {'formula' in g && <p className="m-0 rounded bg-muted/60 px-1.5 py-1 font-mono text-[.78rem]">{g.formula}</p>}
      {live && <p className="m-0 text-[.8rem]"><span className="font-medium">Here:</span> {live}</p>}
      <p className="m-0 text-muted-foreground"><span className="font-medium text-foreground">Why it matters:</span> {g.why}</p>
      {source && <p className="m-0 border-t border-border pt-1.5 text-muted-foreground"><span className="font-medium text-foreground">Default from:</span> {source}</p>}
      <p className="m-0">{routed ? <Link className="text-primary" to={href}>Glossary</Link> : <a className="text-primary" href={href}>Glossary</a>}</p>
    </div>
  )
}

/** A jargon word with its definition one click (or Enter, or tap) away: dotted underline, popover in a portal (never clipped),
 *  Escape closes it and returns focus. Use for labels that are not form labels; form fields use the field info button. */
export function Term({ id, children, live, className }: { id: TermId; children?: ReactNode; live?: ReactNode; className?: string }) {
  return (
    <Popover>
      <PopoverTrigger
        className={cn('cursor-help rounded-sm text-left underline decoration-dotted decoration-muted-foreground/70 underline-offset-[3px] outline-ring focus-visible:outline-2', className)}
        aria-label={`${typeof children === 'string' ? children : GLOSSARY[id].term}: definition`}
      >
        {children ?? GLOSSARY[id].term}
      </PopoverTrigger>
      <PopoverContent className="w-72 font-normal normal-case tracking-normal" align="start"><TermBody id={id} live={live} /></PopoverContent>
    </Popover>
  )
}
