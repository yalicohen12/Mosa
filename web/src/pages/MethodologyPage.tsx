import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Footer } from '../components/Shell'
import { fmtSignedPct } from '../format'
import { useDocTitle } from '../hooks'
import { DISCLAIMER } from '../legal/disclaimer'
import { MOS_OVERVALUED, MOS_UNDERVALUED } from '../verdictConfig'

const Section = ({ id, title, children }: { id: string; title: string; children: ReactNode }) => (
  <section aria-labelledby={id} className="mt-7">
    <h2 id={id} className="text-lg font-semibold">{title}</h2>
    <div className="mt-2 space-y-2 text-[.95rem] leading-relaxed [&_li]:mt-1 [&_ul]:list-disc [&_ul]:pl-5">{children}</div>
  </section>
)

/** Plain-language summary of every model and data source. Source of truth for the maths: docs/models/*.md. */
export default function MethodologyPage() {
  useDocTitle('Methodology · Mosa')
  return (
    <>
      <main className="mx-auto max-w-[78ch] p-4 pt-8">
        <nav className="mb-2"><Link className="text-primary" to="/">← Search</Link></nav>
        <h1 className="text-2xl font-semibold">How Mosa calculates value</h1>
        <p className="mt-2 text-muted-foreground">
          Every number in Mosa is computed from company filings and the assumptions shown next to it. You can change each assumption;
          the defaults are rules applied to a company&apos;s own history, not forecasts or opinions.
        </p>

        <Section id="m-dcf" title="Discounted cash flow (most companies)">
          <ul>
            <li>Revenue grows from a year-1 rate and fades in a straight line to a terminal growth rate (or follows a per-year path you enter).</li>
            <li>The operating (EBIT) margin moves from today&apos;s margin to a target margin. Free cash flow to the firm = after-tax operating profit + depreciation and amortization − capital spending − the change in working capital. Stock-based compensation is treated as a cost.</li>
            <li>Cash flows are discounted at the weighted average cost of capital (WACC): the risk-free rate from the 10-year US Treasury, an equity risk premium, beta, and the after-tax cost of debt.</li>
            <li>The terminal value uses Gordon growth (growth never above the risk-free rate) or an exit EV/EBITDA multiple. The share of value that comes from the terminal value is always shown.</li>
            <li>Enterprise value minus debt, leases, minority interests and preferred stock, plus cash and investments, gives equity value, divided by diluted shares.</li>
            <li>Bear, base and bull scenarios are weighted 25% / 50% / 25% by default.</li>
          </ul>
        </Section>

        <Section id="m-reverse" title="Reverse DCF and sensitivity">
          <p>The reverse DCF solves for the single assumption (for example year-1 growth or WACC) that makes the model value equal today&apos;s price: what the market is implicitly assuming. The sensitivity grid recomputes value across a range of two assumptions at once.</p>
        </Section>

        <Section id="m-mc" title="Monte Carlo">
          <p>Key assumptions are drawn 10,000 times from distributions you can edit, with correlations between them (a Gaussian copula), and the model is valued for each draw. Draws that break the model&apos;s constraints are rejected and counted. The result is a distribution of value, the probability that value exceeds the price, and which inputs matter most. The spread reflects the uncertainty you entered, not the market&apos;s.</p>
        </Section>

        <Section id="m-rel" title="Relative valuation">
          <p>Trailing multiples (P/E, EV/EBITDA, EV/EBIT, EV/FCF and others) are compared with a peer group you can edit and with the company&apos;s own history, measured point-in-time from filing dates. The implied prices are shown on a football-field chart, and can be mixed with the DCF value at a weight you choose.</p>
        </Section>

        <Section id="m-ri" title="Banks and other financials">
          <p>For lenders, debt and deposits are part of operations, so cash-flow models do not apply. Mosa values their equity with a residual-income model: book value plus the present value of returns on equity above the cost of equity.</p>
        </Section>

        <Section id="m-verdict" title="Margin of safety and the verdict">
          <p>Margin of safety = 1 − price ÷ value. By default a company is shown as Undervalued at {fmtSignedPct(MOS_UNDERVALUED, 0)} or more, Overvalued at {fmtSignedPct(MOS_OVERVALUED, 0).replace('-', '−')} or less, and Fair in between. These are display thresholds for orientation, not buy or sell signals. When data quality is low, the verdict is marked low-confidence or withheld.</p>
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
            <li>Default assumptions are not yet calibrated against historical outcomes.</li>
          </ul>
        </Section>

        <p className="mt-8 rounded-lg border border-border bg-card p-3 text-sm">{DISCLAIMER}</p>
      </main>
      <Footer />
    </>
  )
}
