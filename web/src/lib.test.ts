import { describe, expect, it } from 'vitest'
import { cn } from './lib/utils'

describe('cn (reduced tailwind-merge)', () => {
  it('lets a later utility override an earlier one of the same family', () => {
    expect(cn('h-8 px-3 text-sm', 'h-7 px-1.5 text-[.82rem]')).toBe('h-7 px-1.5 text-[.82rem]')
    expect(cn('size-6', 'size-5', false && 'x')).toBe('size-5')
    expect(cn('px-4 py-3.5', 'p-3.5')).toBe('p-3.5')
  })
  it('keeps row and column gaps, and side radii, as separate utilities', () => {
    // the header stats lost their column gap ("$147.21−45.6%−83.7%") because gap-x and gap-y were one group
    expect(cn('flex gap-x-[22px] gap-y-2')).toBe('flex gap-x-[22px] gap-y-2')
    expect(cn('gap-x-2', 'gap-x-4')).toBe('gap-x-4')
    expect(cn('gap-x-2 gap-y-1', 'gap-3')).toBe('gap-3')
    expect(cn('rounded-t-xl rounded-b-none')).toBe('rounded-t-xl rounded-b-none')
    expect(cn('rounded-t-xl', 'rounded-md')).toBe('rounded-md')
  })
  it('never confuses text size, colour and alignment, or border width and colour', () => {
    expect(cn('text-sm text-foreground text-right')).toBe('text-sm text-foreground text-right')
    expect(cn('text-foreground', 'text-primary')).toBe('text-primary')
    expect(cn('px-2 text-right', 'text-left')).toBe('px-2 text-left')
    expect(cn('border-t border-border bg-card')).toBe('border-t border-border bg-card')
  })
})
