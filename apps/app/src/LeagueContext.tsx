import { createContext, useContext, useEffect } from 'react'
import type { League } from './api'

// Applies a league's branding to CSS variables at runtime. Switching leagues
// re-themes the whole app — the visible proof that the super-app adapts.
export function applyBranding(league: League | null) {
  const root = document.documentElement.style
  const b = league?.branding || {}
  root.setProperty('--brand', b.primary || '#16a34a')
  root.setProperty('--accent', b.accent || '#0ea5e9')
  if (b.bg) root.setProperty('--bg', b.bg)
  else root.setProperty('--bg', '#0f172a')
}

const Ctx = createContext<League | null>(null)
export const useLeague = () => useContext(Ctx)

export function LeagueProvider({
  league,
  children,
}: {
  league: League | null
  children: React.ReactNode
}) {
  useEffect(() => {
    applyBranding(league)
  }, [league])
  return <Ctx.Provider value={league}>{children}</Ctx.Provider>
}
