import { PortfolioToday } from '../components/PortfolioToday'
import { Footer } from '../components/Shell'
import { useDocTitle } from '../hooks'

export default function PortfolioPage() {
  useDocTitle('Portfolio · Mosa')
  return (
    <div className="mx-auto max-w-[1500px] p-4">
      <h1 className="mb-3 text-xl font-semibold">Portfolio</h1>
      <PortfolioToday />
      <Footer />
    </div>
  )
}
