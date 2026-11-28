import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import { Announcer } from './components/Announcer'
import { AppBar } from './components/AppBar'
import { FirstVisitNotice } from './components/Disclaimer'
import { Loading } from './components/Loading'
import { PaletteHost } from './components/PaletteHost'
import { RouteFocus } from './components/RouteFocus'
import { ErrorBoundary, NotFound } from './components/Shell'
import { ThresholdsLoader } from './components/ThresholdsLoader'
import { BacktestPage, CompanyPage, PortfolioPage, GlossaryPage, JournalPage, MethodologyPage, SearchPage, SettingsPage } from './pages/lazy'
import { reportInpInDev } from './vitals'
import { initColorTheme } from './colorTheme'


reportInpInDev()
initColorTheme() // index.html already set data-theme before paint; this keeps it following the OS and other tabs

const qc = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <AppBar />
        <ErrorBoundary>
          <Suspense fallback={<Loading>Loading…</Loading>}>
            <Routes>
              <Route path="/" element={<SearchPage />} />
              <Route path="/c/:ticker/:tab?" element={<CompanyPage />} />
              <Route path="/methodology" element={<MethodologyPage />} />
              <Route path="/glossary" element={<GlossaryPage />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="/journal" element={<JournalPage />} />
              <Route path="/portfolio" element={<PortfolioPage />} />
              <Route path="/backtest" element={<BacktestPage />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
          <FirstVisitNotice />
          <RouteFocus />
          <Announcer />
          <PaletteHost />
          <ThresholdsLoader />
        </ErrorBoundary>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
