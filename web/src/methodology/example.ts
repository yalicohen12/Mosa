/** The made-up company the Methodology page follows ($ millions, except per share). Constants for teaching only, not a
 *  second valuation engine: five years and year-end discounting keep the pictures readable. methodology-figures.test.tsx
 *  checks that every figure adds up. */
export const EX = {
  year1: { revenue: 1000, margin: 0.15, ebit: 150, da: 40, capex: 65, nwc: 15 },
  tax: 0.2,
  fcff: [80, 90, 100, 110, 120],
  capital: { riskFree: 0.04, beta: 1.5, erp: 0.05, costOfEquity: 0.115, costOfDebt: 0.05, equityWeight: 0.8 },
  wacc: 0.1,
  pv: [73, 74, 75, 75, 75],
  growth: 0.04,
  terminalValue: 2080,
  pvTerminal: 1292,
  enterpriseValue: 1664,
  debt: 300, leases: 100, cash: 186, stakes: 50,
  equity: 1500,
  shares: 30,
  value: 50,
  price: 55,
  impliedGrowth: 0.046,
  /** Monte Carlo: 100 draws in $5 buckets, labelled by their lower edge. */
  draws: [
    { from: 30, count: 3 }, { from: 35, count: 8 }, { from: 40, count: 17 }, { from: 45, count: 22 }, { from: 50, count: 21 },
    { from: 55, count: 15 }, { from: 60, count: 8 }, { from: 65, count: 4 }, { from: 70, count: 2 },
  ],
  ranges: [{ label: 'Peer multiples', low: 44, high: 62 }, { label: "Company's own history", low: 40, high: 53 }],
  /** A second made-up company, a lender, per share. */
  bank: { book: 40, excess: 12, value: 52 },
}
