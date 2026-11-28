import { PortfolioBacktest } from '../components/PortfolioBacktest'
import { Footer } from '../components/Shell'
import { useDocTitle } from '../hooks'

export default function BacktestPage() {
  useDocTitle('Backtest · Mosa')
  return (
    <div className="mx-auto max-w-[1500px] p-4">
      <h1 className="mb-3 text-xl font-semibold">Backtest</h1>
      <PortfolioBacktest />
      <Footer />
    </div>
  )
}
