import { PortfolioBacktest } from '../components/PortfolioBacktest'
import { Footer } from '../components/Shell'
import { useDocTitle } from '../hooks'

export default function BacktestPage() {
  useDocTitle('Backtest · Mosa')
  return (
    <div className="mx-auto max-w-[1000px] px-4 py-6">
      <h1 className="mt-4 mb-3 text-2xl font-semibold">Backtest</h1>
      <PortfolioBacktest />
      <Footer />
    </div>
  )
}
