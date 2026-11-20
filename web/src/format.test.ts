import { describe, expect, it } from 'vitest'
import { fmtBig, fmtM, fmtPct, fmtSignedPct, fmtUsd } from './format'

describe('money and percent formatting', () => {
  it.each([
    [fmtUsd(-5), '−$5.00'], [fmtUsd(-0.001), '$0.00'],
    [fmtM(-0), '0'], [fmtM(-0.3), '0'], [fmtM(0.4), '0'], [fmtM(-1234.6), '(1,235)'], [fmtM(1234), '1,234'],
    [fmtPct(-0.0123), '−1.2%'], [fmtPct(-0.00001), '0.0%'], [fmtPct(0.25, 0), '25%'],
    [fmtSignedPct(-0.05), '−5.0%'], [fmtSignedPct(0.05), '+5.0%'], [fmtSignedPct(-0.00001), '0.0%'], [fmtSignedPct(0), '0.0%'],
    [fmtBig(999960), '$1.00T'], [fmtBig(999.6), '$1.0B'], [fmtBig(-1200), '−$1.2B'], [fmtBig(-0.2), '$0M'], [fmtBig(2_500_000), '$2.50T'],
  ])('%s is %s', (got, want) => expect(got).toBe(want))
})
