import { PortfolioBacktest } from '../components/PortfolioBacktest'
import { Footer } from '../components/Shell'
import { SignalQuality } from '../components/SignalQuality'
import { useDocTitle } from '../hooks'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

export default function BacktestPage() {
  useDocTitle('Backtest · Mosa')
  return (
    <div className="mx-auto max-w-[1500px] p-4">
      <h1 className="mb-3 text-xl font-semibold">Backtest</h1>
      <Tabs defaultValue="rule">
        <TabsList><TabsTrigger value="rule">Portfolio rule</TabsTrigger><TabsTrigger value="signal">Signal quality</TabsTrigger></TabsList>
        <TabsContent value="rule"><PortfolioBacktest /></TabsContent>
        <TabsContent value="signal"><SignalQuality /></TabsContent>
      </Tabs>
      <Footer />
    </div>
  )
}
