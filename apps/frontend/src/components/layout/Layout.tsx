import { Outlet, matchPath, useLocation } from 'react-router-dom'
import { BottomNav } from './BottomNav'
import { isBloom } from '@/lib/theme'
import { LeafSprig } from '@/components/bloom/Ornaments'
import { XmasScene } from '@/components/bloom/XmasScene'
import { useIsXmas } from '@/lib/skin'

export function Layout() {
  const location = useLocation()
  const isXmas = useIsXmas()
  const tournamentDetailMatch = matchPath('/tournaments/:id', location.pathname)
  const isCreateTournamentPage = Boolean(matchPath('/tournaments/create', location.pathname))
  const isEditTournamentPage = Boolean(matchPath('/tournaments/:id/edit', location.pathname))
  const hideBottomNav = Boolean(
    isCreateTournamentPage
    || isEditTournamentPage
    || (tournamentDetailMatch && /^\d+$/.test(tournamentDetailMatch.params.id ?? ''))
  )

  return (
    <div className="flex flex-col min-h-screen bg-tg-bg max-w-md mx-auto relative">
      {isXmas && <XmasScene />}
      {isBloom && !isXmas && (
        <div aria-hidden className="pointer-events-none fixed inset-0 max-w-md mx-auto z-0">
          <LeafSprig size={110} style={{ top: -18, right: -22, opacity: 0.22, transform: 'rotate(90deg)' }} />
          <LeafSprig size={120} style={{ bottom: 70, left: -30, opacity: 0.18 }} />
        </div>
      )}
      <main
        className={(hideBottomNav ? 'flex-1 overflow-y-auto pb-4' : 'flex-1 overflow-y-auto pb-20') + (isBloom ? ' relative' : '')}
        style={{ paddingTop: 'var(--tg-content-top-padding)' }}
      >
        <Outlet />
      </main>
      {!hideBottomNav && <BottomNav />}
    </div>
  )
}
