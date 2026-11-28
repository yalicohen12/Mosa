import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { MCResult } from './api/types'
import fixture from './fixtures/mc-result.json'

const saved: { name: string; type?: string; data: string | Blob }[] = []
vi.mock('./download', async (orig) => ({ ...(await orig<typeof import('./download')>()), download: (name: string, data: string | Blob, type?: string) => { saved.push({ name, data, type }) } }))
vi.mock('./lib/notify', () => ({ notify: async () => undefined }))
const { ShareCard } = await import('./components/ShareCard')

afterEach(() => { cleanup(); saved.length = 0 })

describe('share card component', () => {
  it('previews the card and downloads it as SVG in the chosen theme', () => {
    render(<ShareCard ticker="AAPL" name="Apple Inc." priceDate="2026-11-20" model="fcff" result={fixture as MCResult} assumptions={null} config={null} />)
    expect(screen.getByRole('img', { name: /AAPL Monte Carlo card/ })).toBeTruthy()
    fireEvent.change(screen.getByLabelText('Card theme'), { target: { value: 'dark' } })
    fireEvent.click(screen.getByRole('button', { name: 'Download SVG' }))
    const [s] = saved
    expect(s.name).toMatch(/^AAPL-\d{4}-\d{2}-\d{2}-mosa-card-dark\.svg$/)
    expect(s.type).toBe('image/svg+xml')
    expect(String(s.data)).toContain('Nov 20, 2026')
    expect(String(s.data)).toContain('#121417') // the dark background
    expect((screen.getByRole('button', { name: 'With .mosa.json' }) as HTMLButtonElement).disabled).toBe(true)
  })
})
