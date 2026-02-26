import { useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { MapPin, Trophy } from 'lucide-react'
import { tournamentsApi, usersApi } from '@/lib/api'
import { getTgUser } from '@/lib/telegram'
import { TournamentListCard, TournamentListCardSkeleton } from '@/components/tournaments/TournamentListCard'
import { Avatar } from '@/components/ui/Avatar'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
}

function formatMetaDateTime(dateStr: string, startTime: string): string {
  const date = new Date(`${dateStr}T00:00:00`)
  const day = date.getDate()
  const month = new Intl.DateTimeFormat('ru-RU', { month: 'short' }).format(date).replace('.', '')
  const weekdayRaw = new Intl.DateTimeFormat('ru-RU', { weekday: 'short' }).format(date).replace('.', '')
  const weekday = weekdayRaw.charAt(0).toUpperCase() + weekdayRaw.slice(1)
  const time = startTime?.slice(0, 5) ?? '00:00'
  return `${day} ${month}, ${weekday} • ${time}`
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
          <p className="ui-text-secondary">Добро пожаловать</p>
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
          className="mx-4 mb-4 rounded-tg p-px bg-[linear-gradient(135deg,var(--brand-accent-primary),var(--brand-accent-secondary))] text-left active:opacity-80"
        >
          <div className="rounded-[15px] p-4 bg-tg-bg">
            <p className="ui-label mb-2">Мой следующий турнир</p>
            <div className="flex flex-col gap-2">
              <p className="text-xs font-semibold text-tg-accent">
                {formatMetaDateTime(myNextTournament.date, myNextTournament.start_time)}
              </p>
              <p className="text-tg-text font-extrabold text-base leading-tight">{myNextTournament.title}</p>
              {myNextTournament.venue_name && (
                <p className="text-xs text-tg-muted inline-flex items-center gap-1.5 w-full">
                  <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
                  <span className="truncate">{myNextTournament.venue_name}</span>
                </p>
              )}
              <div className="text-xs text-tg-muted inline-flex items-center">
                <span>{FORMAT_LABELS[myNextTournament.format] ?? myNextTournament.format}</span>
                <span className="text-[14px] leading-none opacity-80 mx-1">•</span>
                <span>{myNextTournament.min_level}/{myNextTournament.max_level}</span>
              </div>
            </div>
          </div>
        </button>
      ) : (
        <div className="mx-4 mb-4 rounded-tg bg-tg-card border border-tg-border p-4 relative overflow-hidden">
          <Trophy className="absolute right-4 top-1/2 -translate-y-1/2 h-12 w-12 opacity-20 text-tg-text" strokeWidth={1.75} />
          <p className="ui-text-secondary font-semibold mb-1">Турнирная платформа</p>
          <p className="text-tg-text font-extrabold text-lg leading-tight max-w-[80%]">
            Играй турниры — создавай и присоединяйся
          </p>
        </div>
      )}

      <div className="px-4 pb-4">
        <p className="text-[18px] font-semibold text-tg-text mb-3">Ближайшие турниры</p>
        {isLoading ? (
          <div className="flex flex-col gap-2">
            {Array.from({ length: 3 }).map((_, index) => (
              <TournamentListCardSkeleton key={index} />
            ))}
          </div>
        ) : nearestOpenTournaments.length > 0 ? (
          <div className="flex flex-col gap-2">
            {nearestOpenTournaments.slice(0, 5).map((tournament) => (
              <TournamentListCard key={tournament.id} t={tournament} />
            ))}
          </div>
        ) : (
          <div className="bg-tg-card rounded-tg-sm p-4 text-center">
            <p className="text-tg-text font-bold text-sm mb-1">Пока нет открытой регистрации</p>
            <p className="ui-text-secondary">Следи за обновлениями в разделе турниров</p>
          </div>
        )}
        <button
          type="button"
          onClick={() => navigate('/tournaments')}
          className="mt-3 text-sm font-semibold text-tg-accent active:opacity-70"
        >
          Все турниры
        </button>
      </div>
    </div>
  )
}
