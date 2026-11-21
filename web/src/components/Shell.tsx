import { Component, type ErrorInfo, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { DISCLAIMER } from '../legal/disclaimer'

export function Footer() {
  return (
    <footer className="mx-auto mt-6 max-w-[1500px] border-t border-border p-4 text-[.8rem] text-muted-foreground">
      <p className="my-1.5 max-w-[80ch]">
        <strong>Not investment advice.</strong> {DISCLAIMER} Values are estimates, not price targets; you are responsible for your decisions.{' '}
        <Link className="text-primary" to="/methodology">Methodology</Link>{' · '}<Link className="text-primary" to="/glossary">Glossary</Link>{' · '}<Link className="text-primary" to="/journal">Journal</Link>{' · '}<Link className="text-primary" to="/settings">Settings</Link>
      </p>
      <p className="my-1.5 max-w-[80ch]">
        Fundamentals: <a className="text-primary" href="https://www.sec.gov/edgar" rel="noreferrer">SEC EDGAR</a>
        {' · '}Rates: Board of Governors of the Federal Reserve System (H.15) via <a className="text-primary" href="https://fred.stlouisfed.org/series/DGS10" rel="noreferrer">FRED</a>
        {' · '}Prices and sectors: Yahoo Finance, delayed, for personal use only
        {' · '}Industry data: <a className="text-primary" href="https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datacurrent.html" rel="noreferrer">Aswath Damodaran</a>, NYU Stern.
        {' '}Figures are not audited or guaranteed.
      </p>
      <p className="my-1.5">Keyboard: <kbd className="rounded border border-border px-1 font-mono">⌘K</kbd> or <kbd className="rounded border border-border px-1 font-mono">Ctrl+K</kbd> jumps to any company; <kbd className="rounded border border-border px-1 font-mono">?</kbd> lists the shortcuts.</p>
    </footer>
  )
}

export function NotFound() {
  return (
    <>
      <main className="mx-auto max-w-[560px] p-4 pt-[12vh]">
        <h1 className="text-2xl font-semibold">Page not found</h1>
        <p className="mt-2 text-muted-foreground">That address does not exist. <Link className="text-primary" to="/">Search for a company</Link>.</p>
      </main>
      <Footer />
    </>
  )
}

/** A render exception in any child shows a recoverable message instead of a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }
  static getDerivedStateFromError(error: Error) { return { error } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error(error, info.componentStack) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <main className="mx-auto max-w-[560px] p-4 pt-[12vh]" role="alert">
        <h1 className="text-2xl font-semibold">Something went wrong</h1>
        <p className="mt-2 text-muted-foreground">{this.state.error.message}</p>
        <p className="mt-3 flex items-center gap-3"><Button onClick={() => { this.setState({ error: null }) }}>Try again</Button> <a className="text-primary" href="/">Back to search</a></p>
      </main>
    )
  }
}
