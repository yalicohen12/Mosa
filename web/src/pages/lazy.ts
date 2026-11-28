import { lazy } from 'react'

// One chunk per route: the Search page ships without the valuation UI or charts. Kept out of main.tsx so that file
// exports nothing but still satisfies fast refresh.
export const SearchPage = lazy(() => import('./SearchPage'))
export const CompanyPage = lazy(() => import('./CompanyPage'))
export const MethodologyPage = lazy(() => import('./MethodologyPage'))
export const GlossaryPage = lazy(() => import('./GlossaryPage'))
export const SettingsPage = lazy(() => import('./SettingsPage'))
export const JournalPage = lazy(() => import('./JournalPage'))
export const PortfolioPage = lazy(() => import('./PortfolioPage'))
export const BacktestPage = lazy(() => import('./BacktestPage'))
