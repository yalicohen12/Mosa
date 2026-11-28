import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Footer } from '../components/Shell'
import { fmtSignedPct } from '../format'
import { useDocTitle } from '../hooks'
import { DISCLAIMER } from '../legal/disclaimer'
import { DEFAULT_MOS_OVERVALUED, DEFAULT_MOS_UNDERVALUED } from '../verdictConfig'

const Section = ({ id, title, children }: { id: string; title: string; children: ReactNode }) => (
  <section aria-labelledby={id} className="mt-7">
    <h2 id={id} className="text-lg font-semibold">{title}</h2>
    <div className="mt-2 space-y-2 text-[.95rem] leading-relaxed [&_li]:mt-1 [&_ul]:list-disc [&_ul]:pl-5">{children}</div>
  </section>
)

/** Key equations, set as a readable block (one per line). */
const Formula = ({ lines }: { lines: string[] }) => (
  <div role="group" aria-label="Formulas" className="rounded-md border border-border bg-muted/50 px-3 py-2 font-mono text-[.85rem] leading-relaxed">
    {lines.map((l) => <div key={l}>{l}</div>)}
  </div>
)

/** Plain-language summary of every model and data source. Source of truth for the maths: docs/models/*.md. */
export default function MethodologyPage() {
  useDocTitle('Methodology · Mosa')
  return (
    <>
      <main className="mx-auto max-w-[78ch] p-4 pt-8">
        <h1 className="text-2xl font-semibold">How Mosa calculates value</h1>
        <p className="mt-2 text-muted-foreground">
          Every number in Mosa is computed from company filings and the assumptions shown next to it. You can change each assumption;
          the defaults are rules applied to a company&apos;s own history, not forecasts or opinions.
        </p>

        <Section id="m-dcf" title="Discounted cash flow (most companies)">
          <ul>
            <li>Revenue grows from a year-1 rate and fades in a straight line to a terminal growth rate (or follows a per-year path you enter).</li>
            <li>The operating (EBIT) margin moves from today&apos;s margin to a target margin. Free cash flow to the firm = after-tax operating profit + depreciation and amortization − capital spending − the change in working capital. Stock-based compensation is treated as a cost.</li>
            <li>Cash flows are discounted at the weighted average cost of capital (WACC, <a className="text-primary" href="#m-wacc">below</a>).</li>
            <li>The terminal value uses Gordon growth (growth never above the risk-free rate or 3%, and 2% for a company whose revenue has been shrinking) or an exit EV/EBITDA multiple. The share of value that comes from the terminal value is always shown.</li>
            <li>Enterprise value minus debt, leases, minority interests, preferred stock and after-tax pension deficits, plus cash, investments and equity-method stakes, gives equity value, divided by diluted shares.</li>
            <li>Bear, base and bull scenarios are weighted 25% / 50% / 25% by default. They change revenue growth, margins and the exit multiple only; the discount rate and terminal growth are the same in all three.</li>
          </ul>
          <Formula lines={[
            'FCFF(t) = EBIT(t) × (1 − tax rate) + D&A(t) − capex(t) − ΔNWC(t)',
            'Terminal value (Gordon) = FCFF(N+1) ÷ (WACC − g)',
            'Enterprise value = Σ FCFF(t) ÷ (1 + WACC)^t + terminal value ÷ (1 + WACC)^N',
            'Value per share = (enterprise value − debt − leases − minorities − preferred − pensions + cash + stakes) ÷ diluted shares',
          ]} />
        </Section>

        <Section id="m-wacc" title="Discount rate (WACC)">
          <p>The cost of equity is the risk-free rate (10-year US Treasury) plus beta times the equity risk premium. Beta is two-thirds the company&apos;s own Blume-adjusted 5-year weekly regression against the S&amp;P 500 plus one-third the industry&apos;s unlevered beta relevered at the company&apos;s debt-to-equity (the industry beta alone when the regression is unavailable). The cost of debt is taken after tax, and the weights use market values.</p>
          <Formula lines={[
            'Cost of equity = risk-free rate + β × equity risk premium',
            'WACC = E/V × cost of equity + D/V × cost of debt × (1 − tax rate)',
          ]} />
          <p>In the terminal stage beta moves toward 1.0 from either side (a lower rate for high-beta companies, a higher one for low-beta ones), as beta drifts toward the market average once growth matures.</p>
        </Section>

        <Section id="m-reverse" title="Reverse DCF and sensitivity">
          <p>The reverse DCF solves for the single assumption (for example year-1 growth or WACC) that makes the model value equal today&apos;s price: what the market is implicitly assuming. The sensitivity grid recomputes value across a range of two assumptions at once.</p>
        </Section>

        <Section id="m-mc" title="Monte Carlo">
          <p>Key assumptions are drawn 10,000 times from distributions you can edit, with correlations between them (a Gaussian copula), and the model is valued for each draw. Draws that break the model&apos;s constraints are rejected and counted. The result is a distribution of value, the probability that value exceeds the price, and which inputs matter most. The spread reflects the uncertainty you entered, not the market&apos;s.</p>
          <p>Default widths for growth and margin are sized from how wrong the default assumptions were in a point-in-time backtest, scaled by how volatile the company&apos;s own history is.</p>
        </Section>

        <Section id="m-rel" title="Relative valuation">
          <p>Trailing multiples (P/E, EV/EBITDA, EV/EBIT, EV/FCF and others) are compared with a peer group you can edit and with the company&apos;s own history, measured point-in-time from filing dates. The implied prices are shown on a football-field chart, and can be mixed with the DCF value at a weight you choose.</p>
        </Section>

        <Section id="m-ri" title="Banks and other financials">
          <p>For lenders, debt and deposits are part of operations, so cash-flow models do not apply. Mosa values their equity with a residual-income model: book value plus the present value of returns on equity above the cost of equity.</p>
        </Section>

        <Section id="m-verdict" title="Margin of safety and the verdict">
          <p>One number is Mosa&apos;s value: the DCF (or residual-income) value of the inputs on screen. It is called &ldquo;Mosa value&rdquo; with the default inputs and &ldquo;Your value&rdquo; once you edit them, and the header, Summary, chart line and verdict all use it. Other figures are named for what they are: the bear, base and bull scenario values, the scenario-weighted value, the Relative tab&apos;s DCF + multiples mix, and the Monte Carlo median.</p>
          <p>Margin of safety = 1 − price ÷ value. By default a company is shown as Undervalued at {fmtSignedPct(DEFAULT_MOS_UNDERVALUED, 0)} or more, Overvalued at {fmtSignedPct(DEFAULT_MOS_OVERVALUED, 0).replace('-', '−')} or less, and Fair in between; you can set your own thresholds in <Link to="/settings">Settings</Link>. These are display thresholds for orientation, not buy or sell signals. When data quality is low, the verdict is marked low-confidence or withheld.</p>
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

        <p className="mt-8 rounded-lg border border-border bg-card p-3 text-sm">{DISCLAIMER}</p>
      </main>
      <Footer />
    </>
  )
}
