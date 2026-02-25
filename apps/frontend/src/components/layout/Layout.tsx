import { Outlet, matchPath, useLocation } from 'react-router-dom'
import { BottomNav } from './BottomNav'

export function Layout() {
  const location = useLocation()
  const tournamentDetailMatch = matchPath('/tournaments/:id', location.pathname)
  const isCreateTournamentPage = Boolean(matchPath('/tournaments/create', location.pathname))
  const hideBottomNav = Boolean(
    isCreateTournamentPage
    || (tournamentDetailMatch && /^\d+$/.test(tournamentDetailMatch.params.id ?? ''))
  )

  return (
    <div className="flex flex-col min-h-screen bg-tg-bg max-w-md mx-auto relative">
      <main
        className={hideBottomNav ? 'flex-1 overflow-y-auto pb-4' : 'flex-1 overflow-y-auto pb-20'}
        style={{ paddingTop: 'var(--tg-content-top-padding)' }}
      >
        <Outlet />
      </main>
      {!hideBottomNav && <BottomNav />}
    </div>
  )
}
