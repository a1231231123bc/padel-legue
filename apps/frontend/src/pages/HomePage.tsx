import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CalendarDays, Clock3, MapPin, Trophy } from 'lucide-react'
import { tournamentsApi, usersApi } from '@/lib/api'
import { getTgUser } from '@/lib/telegram'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { formatDate } from '@/lib/utils'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
}

function tournamentTimestamp(date: string, startTime: string): number {
  const normalizedTime = startTime?.length >= 5 ? startTime.slice(0, 5) : '00:00'
  const timestamp = new Date(`${date}T${normalizedTime}:00`).getTime()
  return Number.isNaN(timestamp) ? Number.MAX_SAFE_INTEGER : timestamp
}

export function HomePage() {
  const navigate = useNavigate()
  const tgUser = getTgUser()

  const { data: user } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })

  const { data: tournaments, isLoading } = useQuery({
    queryKey: ['tournaments', 'home'],
    queryFn: () => tournamentsApi.list(true),
    staleTime: 30_000,
  })

  const firstName = user?.first_name || tgUser?.first_name || 'Игрок'
  const lastName = user?.last_name || tgUser?.last_name
  const photoUrl = user?.photo_url || tgUser?.photo_url
  const displayName = `${firstName}${lastName ? ` ${lastName}` : ''}`.trim()
  const playerLevel = user?.level ?? '-'

  const nearestOpenTournaments = useMemo(() => {
    if (!tournaments) return []
    const now = Date.now()

    return tournaments
      .filter((t) => t.status === 'registration' && tournamentTimestamp(t.date, t.start_time) >= now)
      .sort((a, b) => tournamentTimestamp(a.date, a.start_time) - tournamentTimestamp(b.date, b.start_time))
  }, [tournaments])

  const myNextTournament = useMemo(() => {
    if (!tournaments || !user?.id) return null
    const now = Date.now()

    const next = tournaments
      .filter((t) =>
        t.status !== 'cancelled'
        && tournamentTimestamp(t.date, t.start_time) >= now
        && (t.participants?.some((participant) => participant.user.id === user.id) ?? false))
      .sort((a, b) => tournamentTimestamp(a.date, a.start_time) - tournamentTimestamp(b.date, b.start_time))[0]

    return next ?? null
  }, [tournaments, user?.id])

  return (
    <div className="flex flex-col min-h-full">
      <div className="flex items-start justify-between gap-3 px-4 pt-4 pb-3">
        <div className="min-w-0">
          <p className="text-tg-muted text-xs">Добро пожаловать</p>
          <div className="mt-1 flex items-center gap-2 min-w-0">
            <p className="text-tg-text font-extrabold text-2xl leading-none truncate">{displayName}</p>
            <span className="inline-flex shrink-0 items-center rounded-full border border-tg-accent/40 bg-tg-accent/10 px-2 py-0.5 text-[11px] font-bold text-tg-accent">
              {playerLevel}
            </span>
          </div>
        </div>
        <button onClick={() => navigate('/profile')} className="active:opacity-70">
          <Avatar firstName={firstName} lastName={lastName} photoUrl={photoUrl} size="md" />
        </button>
      </div>

      {myNextTournament ? (
        <button
          onClick={() => navigate(`/tournaments/${myNextTournament.id}`)}
          className="mx-4 mb-4 rounded-tg bg-tg-card border border-tg-border p-4 text-left active:opacity-80"
        >
          <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-1">Мой следующий турнир</p>
          <p className="text-tg-text font-extrabold text-lg leading-tight mb-1">{myNextTournament.title}</p>
          <p className="text-tg-muted text-xs inline-flex items-center gap-1.5 mb-1">
            <CalendarDays className="h-3.5 w-3.5" strokeWidth={2} />
            {formatDate(myNextTournament.date)}
            <span className="opacity-50">•</span>
            <Clock3 className="h-3.5 w-3.5" strokeWidth={2} />
            {myNextTournament.start_time.slice(0, 5)}
          </p>
          {myNextTournament.venue_name && (
            <p className="text-tg-muted text-xs inline-flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
              {myNextTournament.venue_name}
            </p>
          )}
        </button>
      ) : (
        <div className="mx-4 mb-4 rounded-tg bg-tg-card border border-tg-border p-4 relative overflow-hidden">
          <Trophy className="absolute right-4 top-1/2 -translate-y-1/2 h-12 w-12 opacity-20 text-tg-text" strokeWidth={1.75} />
          <p className="text-tg-muted text-xs font-semibold mb-1">Турнирная платформа</p>
          <p className="text-tg-text font-extrabold text-lg leading-tight max-w-[80%]">
            Играй турниры — создавай и присоединяйся
          </p>
        </div>
      )}

      <div className="px-4 pb-4">
        <p className="text-tg-text font-extrabold text-sm mb-3">Ближайшие турниры</p>
        {isLoading ? (
          <PageSpinner />
        ) : nearestOpenTournaments.length > 0 ? (
          <div className="flex flex-col gap-2">
            {nearestOpenTournaments.slice(0, 5).map((tournament) => {
              return (
                <button
                  key={tournament.id}
                  onClick={() => navigate(`/tournaments/${tournament.id}`)}
                  className="w-full text-left bg-tg-card rounded-tg-sm p-3 active:opacity-80"
                >
                  <div className="flex items-start justify-between gap-2 mb-1">
                    <p className="text-tg-text font-extrabold text-sm leading-tight">{tournament.title}</p>
                    <span className="inline-block text-[10px] font-bold px-2 py-0.5 rounded-full border border-tg-accent/35 text-tg-accent">
                      Регистрация
                    </span>
                  </div>
                  <p className="text-tg-muted text-xs mb-1 inline-flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span>{FORMAT_LABELS[tournament.format] ?? tournament.format}</span>
                    <span className="opacity-50">•</span>
                    <span className="inline-flex items-center gap-1">
                      <CalendarDays className="h-3.5 w-3.5" strokeWidth={2} />
                      {formatDate(tournament.date)}
                    </span>
                    <span className="opacity-50">•</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock3 className="h-3.5 w-3.5" strokeWidth={2} />
                      {tournament.start_time.slice(0, 5)}
                    </span>
                  </p>
                  {tournament.venue_name && (
                    <p className="text-tg-muted text-xs inline-flex items-center gap-1.5">
                      <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
                      {tournament.venue_name}
                    </p>
                  )}
                </button>
              )
            })}
          </div>
        ) : (
          <div className="bg-tg-card rounded-tg-sm p-4 text-center">
            <p className="text-tg-text font-bold text-sm mb-1">Пока нет открытой регистрации</p>
            <p className="text-tg-muted text-xs">Следи за обновлениями в разделе турниров</p>
          </div>
        )}
      </div>
    </div>
  )
}
