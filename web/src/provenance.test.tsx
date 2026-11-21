import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import type { Provenance } from './api/types'
import fixture from './fixtures/provenance.json'
import { ProvenanceTree, visibleRows } from './components/Provenance'

afterEach(cleanup)
const data = fixture as unknown as Provenance

describe('provenance tree (#107)', () => {
  it('fixture: every leaf names a tag and links to an EDGAR filing', () => {
    const leaves = data.nodes.filter((n) => n.children.length === 0)
    expect(leaves.length).toBeGreaterThan(5)
    for (const n of leaves) expect(n.source?.url, n.id).toMatch(/^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/\d+\/\d+\/.+-index\.htm$/)
  })

  it('shows rows in order and hides the children of a collapsed branch', () => {
    const all = new Set(data.nodes.map((n) => n.id))
    expect(visibleRows(data, all).map((r) => r.node.id).slice(0, 4)).toEqual(['vps', 'equity', 'ev', 'pv_fcff'])
    expect(visibleRows(data, new Set(['vps'])).map((r) => r.node.id)).toEqual(['vps', 'equity', 'shares'])
  })

  it('marks fallback tags in text, and links leaves to the filing', () => {
    render(<ProvenanceTree data={data} />)
    expect(screen.getAllByText('fallback tag')).toHaveLength(1)
    const link = screen.getAllByRole('link', { name: /Open the SEC filing/ })[0]
    expect(link.getAttribute('href')).toContain('sec.gov/Archives/edgar/data/')
  })

  it('is keyboard navigable: one tab stop, arrows move, left and right collapse and expand', () => {
    render(<ProvenanceTree data={data} />)
    const tree = screen.getByRole('tree')
    const items = () => within(tree).getAllByRole('treeitem')
    expect(items().filter((i) => i.tabIndex === 0)).toHaveLength(1)
    items()[0].focus()
    fireEvent.keyDown(items()[0], { key: 'ArrowDown' })
    expect(document.activeElement).toBe(items()[1])
    expect(items()[1].getAttribute('aria-level')).toBe('2')
    fireEvent.keyDown(items()[1], { key: 'ArrowLeft' }) // collapse "Equity value"
    expect(items()[1].getAttribute('aria-expanded')).toBe('false')
    expect(items().map((i) => i.textContent).join()).not.toContain('Enterprise value to equity bridge')
    fireEvent.keyDown(items()[1], { key: 'ArrowRight' })
    expect(items()[1].getAttribute('aria-expanded')).toBe('true')
    fireEvent.keyDown(items()[1], { key: 'End' })
    expect(document.activeElement).toBe(items().at(-1))
    fireEvent.keyDown(items().at(-1)!, { key: 'Home' })
    expect(document.activeElement).toBe(items()[0])
  })
})
