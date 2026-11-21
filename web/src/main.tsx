import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import { Announcer } from './components/Announcer'
import { FirstVisitNotice } from './components/Disclaimer'
import { Loading } from './components/Loading'
import { RouteFocus } from './components/RouteFocus'
import { ErrorBoundary, NotFound } from './components/Shell'
import { reportInpInDev } from './vitals'

// One chunk per route: the Search page ships without the valuation UI or charts.
const SearchPage = lazy(() => import('./pages/SearchPage'))
const CompanyPage = lazy(() => import('./pages/CompanyPage'))
const MethodologyPage = lazy(() => import('./pages/MethodologyPage'))

reportInpInDev()

const qc = new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <ErrorBoundary>
          <Suspense fallback={<Loading>Loading…</Loading>}>
            <Routes>
              <Route path="/" element={<SearchPage />} />
              <Route path="/c/:ticker/:tab?" element={<CompanyPage />} />
              <Route path="/methodology" element={<MethodologyPage />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
          <FirstVisitNotice />
          <RouteFocus />
          <Announcer />
        </ErrorBoundary>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
