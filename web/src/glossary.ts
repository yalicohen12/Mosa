/** Plain-language definitions for every term Mosa shows. One entry per concept; <Term> and the /glossary page read this.
 *  `short` is one sentence, `why` says what it changes in the valuation, `formula` is optional plain text. */
export interface GlossaryEntry {
  term: string
  short: string
  why: string
  formula?: string
}

export const GLOSSARY = {
  wacc: {
    term: 'WACC (weighted average cost of capital)',
    short: 'The return investors in the whole company (shareholders and lenders) require, blended by how the company is financed.',
    why: 'It is the discount rate for future cash flows: one point higher usually cuts value by 10–20%.',
    formula: 'WACC = E/V × cost of equity + D/V × cost of debt × (1 − tax rate)',
  },
  cost_of_equity: {
    term: 'Cost of equity',
    short: 'The return shareholders require for holding the stock, given its risk.',
    why: 'It drives WACC for companies with little debt, and is the discount rate in the residual-income model.',
    formula: 'Cost of equity = risk-free rate + β × equity risk premium (+ company-specific premium)',
  },
  risk_free: {
    term: 'Risk-free rate',
    short: 'The yield on the 10-year US Treasury: what an investor earns without taking business risk.',
    why: 'Every other return is built on it, and it caps terminal growth (no company outgrows the economy forever).',
  },
  beta: {
    term: 'Beta (β)',
    short: 'How much the stock has moved with the market: 1.0 moves with it, 1.5 swings 50% more.',
    why: 'Higher beta means a higher cost of equity and a lower value.',
  },
  erp: {
    term: 'Equity risk premium',
    short: 'The extra return investors demand for owning stocks instead of Treasuries, for the market as a whole.',
    why: 'Multiplied by beta, it is the risk part of the cost of equity.',
  },
  cost_of_debt: {
    term: 'Cost of debt',
    short: 'The interest rate the company pays to borrow, before tax.',
    why: 'Interest is tax-deductible, so debt enters WACC at its after-tax cost.',
  },
  debt_weight: {
    term: 'Debt weight (D/V)',
    short: "Debt as a share of the company's total market value (debt plus equity).",
    why: 'More weight on cheaper debt lowers WACC, up to the point where risk rises.',
  },
  revenue_growth: {
    term: 'Revenue growth',
    short: 'How fast sales grow each year. Mosa fades it from the year-1 rate to the final-year rate.',
    why: 'Growth compounds: the first years set the size of every later cash flow.',
  },
  ebit: {
    term: 'EBIT (operating income)',
    short: 'Profit from operations before interest and taxes.',
    why: 'It is the starting point for free cash flow, independent of how the company is financed.',
  },
  ebit_margin: {
    term: 'EBIT margin',
    short: 'Operating income as a share of revenue: how many cents of operating profit each dollar of sales brings.',
    why: 'With growth, it is the main driver of value; the target margin is where the business settles.',
    formula: 'EBIT margin = EBIT ÷ revenue',
  },
  tax_rate: {
    term: 'Tax rate',
    short: 'The share of operating profit paid as tax.',
    why: 'Value is built on after-tax profit, so a higher rate lowers it directly.',
  },
  nopat: {
    term: 'NOPAT',
    short: 'Net operating profit after tax: EBIT minus the tax on it.',
    why: 'It is what the operations earn for all investors before reinvestment.',
    formula: 'NOPAT = EBIT × (1 − tax rate)',
  },
  da: {
    term: 'D&A (depreciation and amortization)',
    short: 'The yearly accounting charge for wear on equipment and for acquired intangibles; not a cash cost.',
    why: 'It is added back to profit to get cash flow, and it is part of EBITDA.',
  },
  capex: {
    term: 'Capex (capital expenditure)',
    short: 'Cash spent on buildings, equipment and other long-lived assets.',
    why: 'Growth needs investment: capex is subtracted from cash flow.',
  },
  nwc: {
    term: 'NWC (net working capital)',
    short: 'Cash tied up in running the business: receivables and inventory, minus payables.',
    why: 'As revenue grows, more cash gets tied up, which reduces free cash flow.',
  },
  sbc: {
    term: 'SBC (stock-based compensation)',
    short: 'Pay given to employees in shares or options rather than cash.',
    why: 'It dilutes shareholders. Mosa treats it as a real cost by default; adding it back raises value.',
  },
  fcff: {
    term: 'FCFF (free cash flow to the firm)',
    short: 'Cash the operations produce after taxes and reinvestment, available to all investors.',
    why: 'The DCF value is the present value of these cash flows.',
    formula: 'FCFF = NOPAT + D&A − capex − Δ NWC',
  },
  discount_factor: {
    term: 'Discount factor',
    short: "What one dollar received in that year is worth today at the WACC.",
    why: 'Later cash flows count for less; the factor shrinks every year.',
    formula: 'Discount factor (year t) = 1 ÷ (1 + WACC)^t',
  },
  terminal_value: {
    term: 'Terminal value',
    short: 'The value of all cash flows after the forecast years, collapsed into one number.',
    why: 'It is often more than half of the total, so the terminal assumptions matter a lot.',
    formula: 'Gordon: FCFF(N+1) ÷ (WACC − g); exit: EBITDA(N) × multiple',
  },
  terminal_growth: {
    term: 'Terminal growth (g)',
    short: 'The growth rate assumed forever after the forecast. Mosa keeps it at or below the risk-free rate.',
    why: 'Small changes move the terminal value a lot, especially when WACC is close to g.',
  },
  epv: {
    term: 'Earnings-power value (EPV)',
    short: 'What the company is worth if today\'s normalised operating earnings continue forever with no growth.',
    why: 'It splits the price into what you pay for earnings you can see now and what you pay for growth, which is the riskier part.',
    formula: 'EPV = revenue × median EBIT margin × (1 − tax rate) ÷ WACC, then the same debt and cash bridge as the DCF',
  },
  ronic: {
    term: 'Return on new capital (terminal ROIC)',
    short: 'The return the company earns on the money it reinvests to keep growing after the forecast.',
    why: 'Growth only adds value when this return beats the discount rate; at a return equal to WACC, faster terminal growth adds nothing.',
    formula: 'Reinvestment = growth ÷ return on new capital × NOPAT; implied return = growth × NOPAT ÷ net reinvestment',
  },
  exit_multiple: {
    term: 'Exit multiple',
    short: 'An EV/EBITDA multiple applied to the last forecast year, instead of a perpetual growth formula.',
    why: 'It ties the terminal value to how similar companies are priced today.',
  },
  tv_share: {
    term: 'Terminal value share',
    short: 'How much of enterprise value comes from the terminal value.',
    why: 'Above about 75%, the result depends mostly on assumptions about the distant future.',
  },
  enterprise_value: {
    term: 'Enterprise value',
    short: 'The value of the operating business, before deciding who owns what (lenders or shareholders).',
    why: 'Equity value is what remains after paying off debt and other claims.',
  },
  equity_value: {
    term: 'Equity value',
    short: 'What belongs to common shareholders: enterprise value minus debt, leases and other claims, plus cash.',
    why: 'Divided by diluted shares, it gives the value per share compared with the price.',
  },
  value_per_share: {
    term: 'Value per share',
    short: "The model's estimate of what one share is worth under the assumptions shown.",
    why: 'It is compared with the market price to get upside and the margin of safety.',
  },
  margin_of_safety: {
    term: 'Margin of safety',
    short: 'How far below the estimated value the price is, as a share of value.',
    why: 'A cushion against being wrong: a 30% margin means value can be 30% lower than estimated before the price is too high.',
    formula: 'Margin of safety = 1 − price ÷ value',
  },
  upside: {
    term: 'Upside',
    short: 'How much the price would have to move to reach the estimated value.',
    why: 'The same gap as the margin of safety, measured from the price instead of from value.',
    formula: 'Upside = value ÷ price − 1',
  },
  scenario_weighted: {
    term: 'Scenario-weighted value',
    short: 'Bear, base and bull values averaged by their probabilities (25% / 50% / 25% by default).',
    why: 'It accounts for an asymmetric bull or bear case that the base case alone hides.',
  },
  reverse_dcf: {
    term: 'Reverse DCF',
    short: "Solves for the single assumption that makes the model's value equal today's price.",
    why: 'It shows what the market is betting on, so you can judge whether that is plausible.',
  },
  sensitivity: {
    term: 'Sensitivity grid',
    short: 'Value recomputed across a range of two assumptions at once.',
    why: 'It shows how much value moves if you are wrong about the two most uncertain inputs.',
  },
  monte_carlo: {
    term: 'Monte Carlo',
    short: 'The model run thousands of times with assumptions drawn at random from ranges you set.',
    why: 'The result is a range of values and a probability, not a single number.',
  },
  p_above_price: {
    term: 'P(value > price)',
    short: 'The share of simulated values that are above the market price.',
    why: "It summarises the odds under your ranges; it is not a forecast of the stock's return.",
  },
  expected_return: {
    term: 'Expected return',
    short: 'The average simulated value compared with the price, as a percentage.',
    why: 'A skewed distribution can have a positive average even when most outcomes are below the price.',
    formula: 'Expected return = mean simulated value ÷ price − 1',
  },
  percentile: {
    term: 'Percentile (P10, P50…)',
    short: 'P10 is the value that 10% of outcomes fall below; P50 is the median.',
    why: 'P10 is a plausible bad case; compare it with the price to see the downside.',
  },
  tornado: {
    term: 'Tornado chart',
    short: 'Each bar shows how far value moves when one assumption swings from low to high, others held fixed.',
    why: 'The longest bars are the assumptions worth researching most.',
  },
  multiple: {
    term: 'Valuation multiple',
    short: 'Price or enterprise value divided by a measure of profit, sales or book value.',
    why: 'Comparing multiples with peers and with history is a quick check on the DCF.',
  },
  ev_ebitda: {
    term: 'EV/EBITDA',
    short: 'Enterprise value divided by operating profit before depreciation and amortization.',
    why: "It compares companies regardless of how they're financed or how they depreciate assets.",
  },
  pe: {
    term: 'P/E',
    short: 'Share price divided by earnings per share.',
    why: 'The most common multiple; meaningless (n/m) when earnings are zero or negative.',
  },
  football_field: {
    term: 'Football field',
    short: 'A chart of value ranges from each method side by side, with the price as a line.',
    why: 'When methods agree, the estimate is more robust; a wide spread means more uncertainty.',
  },
  own_history: {
    term: 'Own-history percentile',
    short: "Where today's multiple sits in the company's own quarterly history (about 10 years).",
    why: 'A multiple at the 90th percentile is expensive relative to how the market usually priced this company.',
  },
  peers: {
    term: 'Peer group',
    short: 'Similar companies used for comparing multiples. You can edit the list.',
    why: 'The comparison is only as good as the peers: change them if they are not true competitors.',
  },
  nm: {
    term: 'n/m (not meaningful)',
    short: 'Shown when a number cannot be interpreted, e.g. a multiple with negative earnings, or too few data points.',
    why: 'Mosa shows n/m rather than a misleading number.',
  },
  ttm: {
    term: 'TTM (trailing twelve months)',
    short: 'The sum of the last four reported quarters.',
    why: 'It is the most recent full-year picture and the starting point of the forecast.',
  },
  base_rate: {
    term: 'Base rate',
    short: 'How a large group of similar US companies actually performed (growth, margins, capex) in the past.',
    why: 'An outside view: an assumption above the 90th percentile needs a strong reason.',
  },
  residual_income: {
    term: 'Residual income',
    short: 'Profit above what shareholders require on the equity they have invested.',
    why: 'For banks and insurers, value = book value plus the present value of future residual income.',
    formula: 'Residual income = (ROE − cost of equity) × book value',
  },
  roe: {
    term: 'ROE (return on equity)',
    short: "Net income as a share of shareholders' equity.",
    why: 'A bank earning ROE above its cost of equity is worth more than its book value.',
  },
  book_value: {
    term: 'Book value',
    short: "Shareholders' equity on the balance sheet: assets minus liabilities.",
    why: 'The anchor of the residual-income model and of P/B multiples.',
  },
} as const satisfies Record<string, GlossaryEntry>

export type TermId = keyof typeof GLOSSARY
export const TERM_IDS = Object.keys(GLOSSARY) as TermId[]
export const glossaryAnchor = (id: TermId) => `g-${id}`
