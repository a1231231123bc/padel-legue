import { StrictMode, Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, useLocation } from 'react-router-dom'
import App from './App'
import { initSentry } from './lib/sentry'
import { applyTheme, isBloom } from './lib/theme'
import './index.css'

// No-op when VITE_SENTRY_DSN is not set
initSentry()
applyTheme()

// Accounting is a separate web page for admins: it opens in a normal browser,
// so it must not go through the Mini App's start-up and onboarding.
const AccountingApp = lazy(() => import('./accounting/AccountingApp'))

function Root() {
  const { pathname } = useLocation()
  if (isBloom && /^\/accounting(\/|$)/.test(pathname)) {
    return (
      <Suspense fallback={null}>
        <AccountingApp />
      </Suspense>
    )
  }
  return <App />
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60,
      retry: 1,
    },
  },
})

// Router basename mirrors Vite's `base` setting from build (see vite.config.ts).
// `import.meta.env.BASE_URL` is the value Vite injected at build time.
// react-router expects no trailing slash unless the basename is "/".
const RAW_BASE = import.meta.env.BASE_URL || '/'
const ROUTER_BASENAME = RAW_BASE === '/' ? '/' : RAW_BASE.replace(/\/$/, '')

const root = document.getElementById('root')!
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter basename={ROUTER_BASENAME}>
        <Root />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
