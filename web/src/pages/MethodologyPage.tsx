import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Footer } from '../components/Shell'
import { fmtPct, fmtSignedPct } from '../format'
import { useDocTitle } from '../hooks'
import { DISCLAIMER } from '../legal/disclaimer'
import { EX } from '../methodology/example'
import { Bands, Columns, Figure, Ranges, Split, Waterfall } from '../methodology/Figures'
import { DEFAULT_MOS_OVERVALUED, DEFAULT_MOS_UNDERVALUED } from '../verdictConfig'

const Section = ({ id, title, children }: { id: string; title: string; children: ReactNode }) => (
  <section aria-labelledby={id} className="mt-12">
    <h2 id={id} className="scroll-mt-20 text-lg font-semibold text-balance">{title}</h2>
    <div className="mt-3 space-y-3 text-[.95rem] leading-relaxed [&_li]:mt-1 [&_ul]:list-disc [&_ul]:pl-5">{children}</div>
  </section>
)

/** Key equations, set as a readable block (one per line). */
const Formula = ({ lines }: { lines: string[] }) => (
  <div role="group" aria-label="Formulas" className="rounded-md border border-border bg-muted/50 px-3 py-2 font-mono text-[.85rem] leading-relaxed">
    {lines.map((l) => <div key={l}>{l}</div>)}
  </div>
)

const Details = ({ children }: { children: ReactNode }) => (
  <details>
    <summary className="cursor-pointer py-1 font-medium text-primary">Details</summary>
    <div className="mt-1 space-y-2">{children}</div>
  </details>
)

const m = (n: number) => `$${n.toLocaleString('en-US')}`
const yr = (i: number) => `Year ${i + 1}`
const pvCash = EX.pv.reduce((a, b) => a + b, 0)
const tvShare = EX.pvTerminal / EX.enterpriseValue
const mos = 1 - EX.price / EX.value
// price at which each band starts, from MoS = 1 - price / value
const underBelow = EX.value * (1 - DEFAULT_MOS_UNDERVALUED)
const overAbove = EX.value * (1 - DEFAULT_MOS_OVERVALUED)
const lastCash = EX.fcff[EX.fcff.length - 1]
const nextCash = lastCash * (1 + EX.growth)
// the terminal value's derivation, one line per operation
const TV_STEPS = [
  ['Grow the last forecast year by one more year', `${m(lastCash)} × ${(1 + EX.growth).toFixed(2)} = $${nextCash.toFixed(2)}`],
  ['Value that cash growing forever, as of year 5', `$${nextCash.toFixed(2)} ÷ (${fmtPct(EX.wacc, 0)} − ${fmtPct(EX.growth, 0)}) = ${m(EX.terminalValue)}`],
  ['Discount it five years back to today', `${m(EX.terminalValue)} ÷ ${(1 + EX.wacc).toFixed(2)}^${EX.fcff.length} = ${m(EX.pvTerminal)}`],
] as const
const above = EX.draws.filter((d) => d.from >= EX.price).reduce((a, d) => a + d.count, 0)

const STEPS = [
  ['m-dcf', 'Forecast'], ['m-wacc', 'Discount'], ['m-terminal', 'Beyond'], ['m-bridge', 'Per share'], ['m-verdict', 'Compare'],
] as const

/** Plain-language, picture-first summary of every model and data source. Source of truth for the maths: docs/models/*.md. */
export default function MethodologyPage() {
  useDocTitle('Methodology · Mosa')
  const y = EX.year1
  const c = EX.capital
  return (
    <>
      <main className="mx-auto max-w-[78ch] p-4 pt-8">
        <h1 className="text-2xl font-semibold">How Mosa calculates value</h1>
        <p className="mt-2 text-muted-foreground">
          Every number in Mosa is computed from company filings and the assumptions shown next to it. You can change each assumption;
          the defaults are rules applied to a company&apos;s own history, not forecasts or opinions.
        </p>
        <p className="mt-4">
          Most companies are valued with a discounted cash flow. Follow its five steps with a made-up company: amounts are in millions
          unless they are per share, and the forecast is shortened to five years (real valuations use ten by default).
        </p>
        <nav aria-label="The five steps" className="mt-3">
          <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5">
            {STEPS.map(([id, label], i) => (
              <li key={id}>
                <a href={`#${id}`} className="block rounded-md border border-border bg-card px-3 py-2 text-[.85rem] outline-ring hover:text-primary focus-visible:outline-2">
                  <span className="tabular-nums text-muted-foreground">{i + 1}. </span>{label}
                </a>
              </li>
            ))}
          </ol>
        </nav>

        <Section id="m-dcf" title="1. Forecast the cash the business produces">
          <p>Start from revenue, keep what is left after costs and tax, then subtract what the business must reinvest. The rest is free cash flow.</p>
          <Figure
            alt={`Year 1 of the made-up company: operating profit after tax ${m(y.ebit * (1 - EX.tax))}, plus depreciation ${m(y.da)}, minus capital spending ${m(y.capex)}, minus working capital ${m(y.nwc)}, leaves free cash flow of ${m(EX.fcff[0])}.`}
            caption={`Year 1: revenue ${m(y.revenue)} at a ${fmtPct(y.margin, 0)} operating margin is ${m(y.ebit)} of operating profit, taxed at ${fmtPct(EX.tax, 0)}.`}>
            <Waterfall fmt={m} steps={[
              { label: 'Profit after tax', amount: y.ebit * (1 - EX.tax), total: true },
              { label: 'Depreciation', amount: y.da },
              { label: 'Capital spending', amount: -y.capex },
              { label: 'Working capital', amount: -y.nwc },
              { label: 'Free cash flow', amount: EX.fcff[0], total: true },
            ]} />
          </Figure>
          <Figure alt={`Free cash flow in years 1 to 5: ${EX.fcff.map(m).join(', ')}.`} caption="The same calculation, repeated for each forecast year.">
            <Columns height="h-24" items={EX.fcff.map((f, i) => ({ label: yr(i), value: f, text: m(f) }))} />
          </Figure>
          <Formula lines={['FCFF(t) = EBIT(t) × (1 − tax rate) + D&A(t) − capex(t) − ΔNWC(t)']} />
          <Details>
            <ul>
              <li>Revenue grows from a year-1 rate and fades in a straight line to a terminal growth rate (or follows a per-year path you enter).</li>
              <li>The operating (EBIT) margin moves from today&apos;s margin to a target margin. Free cash flow to the firm = after-tax operating profit + depreciation and amortization − capital spending − the change in working capital. Stock-based compensation is treated as a cost.</li>
            </ul>
          </Details>
        </Section>

        <Section id="m-wacc" title="2. Discount it to today (WACC)">
          <p>Money later is worth less than money now. The discount rate is what lenders and shareholders require for waiting and taking risk: the weighted average cost of capital.</p>
          <Figure
            alt={`Discount rate: ${fmtPct(c.equityWeight, 0)} equity costing ${fmtPct(c.costOfEquity)} and ${fmtPct(1 - c.equityWeight, 0)} debt costing ${fmtPct(c.costOfDebt * (1 - EX.tax))} after tax average to ${fmtPct(EX.wacc)}.`}
            caption={`Cost of equity ${fmtPct(c.costOfEquity)} = ${fmtPct(c.riskFree, 0)} risk-free + ${c.beta} beta × ${fmtPct(c.erp, 0)} premium. Debt costs ${fmtPct(c.costOfDebt, 0)} before tax. Blended: ${fmtPct(EX.wacc, 0)}.`}>
            <Split parts={[
              { label: `Equity, ${fmtPct(c.equityWeight, 0)}`, share: c.equityWeight, text: fmtPct(c.costOfEquity), strong: true },
              { label: `Debt after tax, ${fmtPct(1 - c.equityWeight, 0)}`, share: 1 - c.equityWeight, text: fmtPct(c.costOfDebt * (1 - EX.tax)) },
            ]} />
          </Figure>
          <Figure
            alt={`At ${fmtPct(EX.wacc, 0)}, the five cash flows ${EX.fcff.map(m).join(', ')} are worth ${EX.pv.map(m).join(', ')} today, ${m(pvCash)} in total.`}
            caption={`Dashed: cash received that year. Filled: what it is worth today at ${fmtPct(EX.wacc, 0)}. Together ${m(pvCash)}.`}>
            <Columns items={EX.fcff.map((f, i) => ({ label: yr(i), value: EX.pv[i], text: m(EX.pv[i]), ghost: f, ghostText: m(f) }))} />
          </Figure>
          <Formula lines={[
            'Cost of equity = risk-free rate + β × equity risk premium',
            'WACC = E/V × cost of equity + D/V × cost of debt × (1 − tax rate)',
          ]} />
          <Details>
            <p>The cost of equity is the risk-free rate (10-year US Treasury) plus beta times the equity risk premium. Beta is two-thirds the company&apos;s own Blume-adjusted 5-year weekly regression against the S&amp;P 500 plus one-third the industry&apos;s unlevered beta relevered at the company&apos;s debt-to-equity (the industry beta alone when the regression is unavailable). The cost of debt is taken after tax, and the weights use market values.</p>
            <p>In the terminal stage beta moves toward 1.0 from either side (a lower rate for high-beta companies, a higher one for low-beta ones), as beta drifts toward the market average once growth matures.</p>
          </Details>
        </Section>

        <Section id="m-terminal" title="3. Count the years beyond the forecast">
          <p>The business does not stop after the forecast. Everything later is summed into one terminal value, here assuming cash keeps growing {fmtPct(EX.growth, 0)} a year.</p>
          <ol className="!list-none !pl-0 space-y-2">
            {TV_STEPS.map(([what, working], i) => (
              <li key={what} className="rounded-md border border-border bg-card px-3 py-2">
                <div className="text-[.85rem] text-muted-foreground">{i + 1}. {what}</div>
                <div className="font-semibold tabular-nums">{working}</div>
              </li>
            ))}
          </ol>
          <p>Why divide? A payment that grows {fmtPct(EX.growth, 0)} a year forever, discounted at {fmtPct(EX.wacc, 0)}, is worth the next payment divided by the gap between the two rates. A smaller gap means a much larger value: at {fmtPct(EX.impliedGrowth)} growth instead, the same company is worth about ${EX.price} a share rather than ${EX.value}.</p>
          <Figure
            alt={`Enterprise value ${m(EX.enterpriseValue)}: ${m(pvCash)} from the five forecast years and ${m(EX.pvTerminal)}, or ${fmtPct(tvShare, 0)}, from the terminal value.`}
            caption={`Enterprise value is ${m(pvCash)} + ${m(EX.pvTerminal)} = ${m(EX.enterpriseValue)}, and most of it rests on this step.`}>
            <Split parts={[
              { label: 'Years 1–5', share: 1 - tvShare, text: m(pvCash), strong: true },
              { label: `Terminal value, ${fmtPct(tvShare, 0)}`, share: tvShare, text: m(EX.pvTerminal) },
            ]} />
          </Figure>
          <Formula lines={[
            'Terminal value (Gordon) = FCFF(N+1) ÷ (WACC − g)',
            'Enterprise value = Σ FCFF(t) ÷ (1 + WACC)^t + terminal value ÷ (1 + WACC)^N',
          ]} />
          <Details>
            <p>The terminal value uses Gordon growth (growth never above the risk-free rate or 3%, and 2% for a company whose revenue has been shrinking) or an exit EV/EBITDA multiple. The share of value that comes from the terminal value is always shown.</p>
          </Details>
        </Section>

        <Section id="m-bridge" title="4. Get from the whole business to one share">
          <p>Enterprise value belongs to everyone who funded the business. Subtract what is owed, add what is held, and divide by the number of shares.</p>
          <Figure
            alt={`Enterprise value ${m(EX.enterpriseValue)} minus debt ${m(EX.debt)} and leases ${m(EX.leases)}, plus cash ${m(EX.cash)} and investments ${m(EX.stakes)}, is equity of ${m(EX.equity)}. Over ${EX.shares} million shares that is $${EX.value} a share.`}
            caption={<>{m(EX.equity)} of equity ÷ {EX.shares} million shares = <strong className="text-foreground">${EX.value} a share</strong>.</>}>
            <Waterfall fmt={m} steps={[
              { label: 'Enterprise value', amount: EX.enterpriseValue, total: true },
              { label: 'Debt', amount: -EX.debt },
              { label: 'Leases', amount: -EX.leases },
              { label: 'Cash and securities', amount: EX.cash },
              { label: 'Investments and stakes', amount: EX.stakes },
              { label: 'Equity value', amount: EX.equity, total: true },
            ]} />
          </Figure>
          <Formula lines={['Value per share = (enterprise value − debt − leases − minorities − preferred − pensions + cash + stakes) ÷ diluted shares']} />
          <Details>
            <ul>
              <li>Enterprise value minus debt, leases, minority interests, preferred stock and after-tax pension deficits, plus cash, short- and long-term securities, equity-method stakes and non-traded investments (after an assumed 21% tax), gives equity value, divided by diluted shares.</li>
              <li>Bear, base and bull scenarios are weighted 25% / 50% / 25% by default. They change revenue growth, margins and the exit multiple only; the discount rate and terminal growth are the same in all three.</li>
            </ul>
          </Details>
        </Section>

        <Section id="m-verdict" title="5. Compare with the price (margin of safety)">
          <p>Margin of safety = 1 − price ÷ value. At a ${EX.price} price against a ${EX.value} value it is {fmtSignedPct(mos, 0)}, which falls in the Fair band.</p>
          <Figure
            alt={`Value $${EX.value}. Undervalued at a price of $${underBelow} or less, Overvalued at $${overAbove} or more, Fair in between. The price of $${EX.price} is Fair.`}
            caption={`Bands for a value of $${EX.value}, using the default thresholds.`}>
            <Bands min={20} max={60} price={EX.price} priceText={`Price $${EX.price}`} zones={[
              { label: 'Undervalued', from: 20, to: underBelow, tone: 'under', text: `$${underBelow} or less` },
              { label: 'Fair', from: underBelow, to: overAbove, tone: 'fair', text: 'in between' },
              { label: 'Overvalued', from: overAbove, to: 60, tone: 'over', text: `$${overAbove} or more` },
            ]} />
          </Figure>
          <p>By default a company is shown as Undervalued at {fmtSignedPct(DEFAULT_MOS_UNDERVALUED, 0)} or more, Overvalued at {fmtSignedPct(DEFAULT_MOS_OVERVALUED, 0).replace('-', '−')} or less, and Fair in between; you can set your own thresholds in <Link className="text-primary underline" to="/settings">Settings</Link>. These are display thresholds for orientation, not buy or sell signals. When data quality is low, the verdict is marked low-confidence or withheld.</p>
          <Details>
            <p>One number is Mosa&apos;s value: the DCF (or residual-income) value of the inputs on screen. It is called &ldquo;Mosa value&rdquo; with the default inputs and &ldquo;Your value&rdquo; once you edit them, and the header, Summary, chart line and verdict all use it. Other figures are named for what they are: the bear, base and bull scenario values, the scenario-weighted value, the Relative tab&apos;s DCF + multiples mix, and the Monte Carlo median.</p>
          </Details>
        </Section>

        <Section id="m-reverse" title="Reverse DCF and sensitivity">
          <p>Run the model backwards: which single assumption would make value equal today&apos;s price? That is what the market is implicitly assuming.</p>
          <Figure
            alt={`With terminal growth of ${fmtPct(EX.growth)} the value is $${EX.value}. Raising it to about ${fmtPct(EX.impliedGrowth)} makes the value equal the $${EX.price} price.`}
            caption="Everything else is held still while one assumption is solved for.">
            <Columns height="h-24" items={[
              { label: `Growth ${fmtPct(EX.growth)}`, value: EX.value, text: `$${EX.value}`, strong: false },
              { label: `Growth ${fmtPct(EX.impliedGrowth)}`, value: EX.price, text: `$${EX.price} = price` },
            ]} />
          </Figure>
          <Details>
            <p>The reverse DCF solves for the single assumption (for example year-1 growth or WACC) that makes the model value equal today&apos;s price: what the market is implicitly assuming. The sensitivity grid recomputes value across a range of two assumptions at once.</p>
          </Details>
        </Section>

        <Section id="m-mc" title="Monte Carlo">
          <p>Instead of one guess per assumption, draw thousands and value each. The spread of results shows how much the answer depends on what you do not know.</p>
          <Figure
            alt={`Illustrative histogram of 100 draws between $20 and $65 a share, peaking around $35 to $45. ${above} of them are above the $${EX.price} price.`}
            caption={`100 illustrative draws in $5 steps. Filled: the ${above} worth more than the $${EX.price} price.`}>
            <Columns height="h-24" items={EX.draws.map((d) => ({ label: `$${d.from}`, value: d.count, text: String(d.count), strong: d.from >= EX.price }))} />
          </Figure>
          <Details>
            <p>Key assumptions are drawn 10,000 times from distributions you can edit, with correlations between them (a Gaussian copula), and the model is valued for each draw. Draws that break the model&apos;s constraints are rejected and counted. The result is a distribution of value, the probability that value exceeds the price, and which inputs matter most. The spread reflects the uncertainty you entered, not the market&apos;s.</p>
            <p>Default widths for growth and margin are sized from how wrong the default assumptions were in a point-in-time backtest, scaled by how volatile the company&apos;s own history is.</p>
          </Details>
        </Section>

        <Section id="m-rel" title="Relative valuation">
          <p>A second opinion: what would the share be worth at the multiples of similar companies, or at the company&apos;s own past multiples?</p>
          <Figure
            alt={`${EX.ranges.map((r) => `${r.label} imply $${r.low} to $${r.high}`).join('. ')}. The cash-flow value is $${EX.value} and the price $${EX.price}.`}>
            <Ranges min={25} max={55} rows={EX.ranges.map((r) => ({ ...r, text: `$${r.low}–$${r.high}` }))}
              markers={[{ at: EX.value, text: `Cash-flow value $${EX.value}`, primary: true }, { at: EX.price, text: `Price $${EX.price}` }]} />
          </Figure>
          <Details>
            <p>Trailing multiples (P/E, EV/EBITDA, EV/EBIT, EV/FCF and others) are compared with a peer group you can edit and with the company&apos;s own history, measured point-in-time from filing dates. The implied prices are shown on a football-field chart, and can be mixed with the DCF value at a weight you choose.</p>
          </Details>
        </Section>

        <Section id="m-ri" title="Banks and other financials">
          <p>For lenders, debt and deposits are part of operations, so cash-flow models do not apply. Value starts at book value and adds what the bank earns above what shareholders require.</p>
          <Figure
            alt={`A made-up bank: book value $${EX.bank.book} a share plus $${EX.bank.excess} from returns above the cost of equity gives $${EX.bank.value}.`}
            caption={`A made-up bank, per share: $${EX.bank.book} + $${EX.bank.excess} = $${EX.bank.value}.`}>
            <Split parts={[
              { label: 'Book value', share: EX.bank.book / EX.bank.value, text: `$${EX.bank.book}`, strong: true },
              { label: 'Excess returns', share: EX.bank.excess / EX.bank.value, text: `$${EX.bank.excess}` },
            ]} />
          </Figure>
          <Details>
            <p>Mosa values their equity with a residual-income model: book value plus the present value of returns on equity above the cost of equity.</p>
          </Details>
        </Section>

        <Section id="m-data" title="Data sources and freshness">
          <ul>
            <li><strong>Financial statements:</strong> SEC EDGAR XBRL company facts, as filed. Each company page shows the as-of date and any data-quality flags.</li>
            <li><strong>Prices, sector and industry:</strong> Yahoo Finance, delayed. Personal, non-commercial use only.</li>
            <li><strong>Risk-free rate:</strong> FRED, 10-year US Treasury constant maturity (DGS10).</li>
            <li><strong>Equity risk premium, industry betas and multiples:</strong> Aswath Damodaran&apos;s data sets (NYU Stern), refreshed yearly.</li>
          </ul>
          <p>Figures are not audited. Filings can be restated, tags vary between companies, and prices can be wrong or late.</p>
        </Section>

        <Section id="m-limits" title="Limitations">
          <ul>
            <li>There are no analyst forecasts; defaults extrapolate history, which can miss turning points.</li>
            <li>Results are sensitive to the terminal value and the discount rate.</li>
            <li>In a point-in-time backtest of about 190 large US companies (2014–2020), default values were close to prices on average (median value ÷ price 0.94), but cheap-looking stocks did not go on to beat the market. Treat a gap between value and price as a question to investigate, not a signal.</li>
          </ul>
        </Section>

        <p className="mt-12 rounded-lg border border-border bg-card p-3 text-sm">{DISCLAIMER}</p>
      </main>
      <Footer />
    </>
  )
}
