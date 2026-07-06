import { useState } from 'react'
import type { AuthUser, League, Season } from './api'
import * as session from './session'
import { LeagueProvider } from './LeagueContext'
import { Login } from './pages/Login'
import { LeaguePicker } from './pages/LeaguePicker'
import { LeagueHome } from './pages/LeagueHome'
import { SeasonView } from './pages/SeasonView'

// Minimal state-based router. Auth gate first (Login → app), then three
// screens: pick a league → league home → season standings.
type Route =
  | { name: 'picker' }
  | { name: 'league'; league: League }
  | { name: 'season'; league: League; season: Season }

export default function App() {
  const [user, setUser] = useState<AuthUser | null>(session.currentUser())
  const [route, setRoute] = useState<Route>({ name: 'picker' })

  if (!user) return <Login onAuthed={setUser} />

  const activeLeague = route.name === 'picker' ? null : route.league
  const logout = () => {
    session.logout()
    setUser(null)
    setRoute({ name: 'picker' })
  }

  return (
    <LeagueProvider league={activeLeague}>
      {route.name === 'picker' && (
        <LeaguePicker user={user} onLogout={logout} onPick={(league) => setRoute({ name: 'league', league })} />
      )}
      {route.name === 'league' && (
        <LeagueHome
          league={route.league}
          onBack={() => setRoute({ name: 'picker' })}
          onSeason={(season) => setRoute({ name: 'season', league: route.league, season })}
        />
      )}
      {route.name === 'season' && (
        <SeasonView
          league={route.league}
          season={route.season}
          onBack={() => setRoute({ name: 'league', league: route.league })}
        />
      )}
    </LeagueProvider>
  )
}
