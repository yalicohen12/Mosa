import { describe, expect, it } from 'vitest'
import { stockTradeTip } from './portfolioOptions'

const walk = [{ date: '2023-03-01', close: 30, value: 40 }, { date: '2023-04-10', close: 33, value: 40 }, { date: '2023-08-04', close: 50, value: 45 }].map((w) => ({ ...w, bear: w.value, bull: w.value }))
const rows = [{ ticker: 'UBER', sector: 'Tech', buy: '2023-03-31', sell: '2023-07-28', buyPrice: 31.7, sellPrice: 48.14, ret: 0.519, days: 119, open: false }]

describe('stockTradeTip', () => {
  it('sell marker shows the trade, not an older walk date', () => {
    const s = stockTradeTip([{ seriesType: 'scatter', seriesName: 'Sold', value: ['2023-07-28', 48.14] }], walk, rows)
    expect(s).toContain('Sold 2023-07-28')
    expect(s).toContain('$48.14')
    expect(s).toContain('+51.9%')
    expect(s).toContain('held 119 days')
  })
  it('buy marker shows the trade', () => {
    expect(stockTradeTip([{ seriesType: 'scatter', seriesName: 'Bought', value: ['2023-03-31', 31.7] }], walk, rows)).toContain('Bought 2023-03-31')
  })
  it('line hover uses the axis date: walk point at or before it', () => {
    expect(stockTradeTip([{ seriesType: 'line', value: ['2023-07-28', 48], axisValue: Date.parse('2023-07-28') }], walk, rows)).toContain('2023-04-10')
    expect(stockTradeTip([{ seriesType: 'line', axisValue: Date.parse('2023-08-04') }], walk, rows)).toContain('2023-08-04')
  })
})
