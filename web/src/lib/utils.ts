import { clsx, type ClassValue } from 'clsx'
import { createTailwindMerge } from 'tailwind-merge'

// tailwind-merge with only the class groups this app overrides (sizing, spacing, type, colour, radius).
// The default config is ~110 kB of source (~7 kB gzip) of which we use a fraction; add a group here when a component
// starts overriding another utility family (an unlisted family is simply not de-duplicated, never wrongly dropped).
// theme colours from index.css (exact names, so text-left / text-center are never mistaken for colours)
const COLORS = ['foreground', 'background', 'primary', 'primary-foreground', 'muted-foreground', 'secondary-foreground', 'accent-foreground', 'card-foreground', 'popover-foreground', 'destructive', 'warn', 'undervalued', 'overvalued', 'current', 'inherit']
const isAny = () => true
const isTshirtSize = (v: string) => /^(\d*(xs|sm|md|lg|xl))$/.test(v)
const isArbitraryLength = (v: string) => /^\[[\d.]+(px|rem|em|ch|vh|vw)\]$/.test(v)
const of = (...keys: string[]) => Object.fromEntries(keys.map((k) => [k, [{ [k]: [isAny] }]]))
const twMerge = createTailwindMerge(() => ({
  cacheSize: 256,
  theme: {},
  classGroups: {
    // per-axis / per-side families need their own groups: with only `gap` (or `rounded`) registered, the catch-all value
    // validator swallows gap-x-* / gap-y-* (rounded-t-* ...) into one group and the first class was silently dropped
    ...of('w', 'h', 'size', 'min-w', 'min-h', 'max-w', 'p', 'px', 'py', 'pl', 'pr', 'pt', 'pb', 'm', 'ml', 'mt', 'mb', 'gap', 'gap-x', 'gap-y',
      'rounded', 'rounded-t', 'rounded-b', 'rounded-l', 'rounded-r', 'bg', 'leading', 'tracking', 'opacity'),
    'font-size': [{ text: ['base', isTshirtSize, isArbitraryLength] }], // before the catch-all colour group so text-sm / text-[.8rem] are sizes
    'text-align': [{ text: ['left', 'center', 'right', 'justify'] }],
    'text-color': [{ text: COLORS }],
    'font-weight': [{ font: ['normal', 'medium', 'semibold', 'bold'] }],
  },
  conflictingClassGroups: {
    size: ['w', 'h'], p: ['px', 'py', 'pl', 'pr', 'pt', 'pb'], px: ['pl', 'pr'], py: ['pt', 'pb'], m: ['ml', 'mt', 'mb'],
    gap: ['gap-x', 'gap-y'], rounded: ['rounded-t', 'rounded-b', 'rounded-l', 'rounded-r'],
  },
  conflictingClassGroupModifiers: {},
  orderSensitiveModifiers: [],
}))

export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs))
