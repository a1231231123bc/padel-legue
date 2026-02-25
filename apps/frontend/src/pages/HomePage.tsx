import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { MapPin, Plus, Trophy, Waves } from 'lucide-react'
import { tournamentsApi, usersApi } from '@/lib/api'
import { getTgUser } from '@/lib/telegram'
import { Avatar } from '@/components/ui/Avatar'
import { Badge } from '@/components/ui/Badge'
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

const STATUS_BADGE: Record<string, { label: string; variant: 'accent' | 'purple' | 'muted' }> = {
  draft: { label: 'Черновик', variant: 'muted' },
  registration: { label: 'Регистрация', variant: 'accent' },
  active: { label: 'Идёт', variant: 'purple' },
  completed: { label: 'Завершён', variant: 'muted' },
  cancelled: { label: 'Отменён', variant: 'muted' },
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
    queryKey: ['tournaments', 'home-open'],
    queryFn: () => tournamentsApi.list(false),
    staleTime: 30_000,
  })

  const firstName = user?.first_name || tgUser?.first_name || 'Игрок'
  const lastName = user?.last_name || tgUser?.last_name
  const photoUrl = user?.photo_url || tgUser?.photo_url
  const canCreateTournament = user
    ? (user.role === 'admin' || user.role === 'superadmin' || (user.role === 'organizer' && user.organizer_approved))
    : false

  return (
    <div className="flex flex-col min-h-full">
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <div>
          <p className="text-tg-muted text-xs">Добро пожаловать</p>
          <p className="text-tg-text font-extrabold text-base leading-tight">{firstName}</p>
        </div>
        <button onClick={() => navigate('/profile')} className="active:opacity-70">
          <Avatar firstName={firstName} lastName={lastName} photoUrl={photoUrl} size="md" />
        </button>
      </div>

      <div className="mx-4 mb-4 rounded-tg bg-gradient-to-br from-tg-accent2/80 to-tg-accent/60 p-4 relative overflow-hidden">
        <Trophy className="absolute right-4 top-1/2 -translate-y-1/2 h-11 w-11 opacity-20 text-tg-text" strokeWidth={1.75} />
        <p className="text-tg-text text-xs font-semibold opacity-80 mb-1">Турнирная платформа</p>
        <p className="text-tg-text font-extrabold text-lg leading-tight mb-3">
          Играй турниры —<br />создавай и присоединяйся
        </p>
        <div className="flex items-center gap-2">
          {canCreateTournament && (
            <button
              onClick={() => navigate('/tournaments/create')}
              className="bg-white/15 text-tg-text text-sm font-bold px-4 py-1.5 rounded-full active:opacity-70"
            >
              <span className="inline-flex items-center gap-1.5">
                <Plus className="h-4 w-4" strokeWidth={2} />
                Создать
              </span>
            </button>
          )}
          <button
            onClick={() => navigate('/tournaments')}
            className="bg-black/15 text-tg-text text-sm font-bold px-4 py-1.5 rounded-full active:opacity-70"
          >
            Все турниры
          </button>
        </div>
      </div>

      <div className="px-4 pb-4">
        <p className="text-tg-text font-extrabold text-sm mb-3">Ближайшие турниры</p>
        {isLoading ? (
          <PageSpinner />
        ) : tournaments && tournaments.length > 0 ? (
          <div className="flex flex-col gap-2">
            {tournaments.slice(0, 5).map((tournament) => {
              const statusBadge = STATUS_BADGE[tournament.status] ?? STATUS_BADGE.draft
              return (
                <button
                  key={tournament.id}
                  onClick={() => navigate(`/tournaments/${tournament.id}`)}
                  className="w-full text-left bg-tg-card rounded-tg-sm p-3 active:opacity-80"
                >
                  <div className="flex items-start justify-between gap-2 mb-1">
                    <p className="text-tg-text font-extrabold text-sm leading-tight">{tournament.title}</p>
                    <Badge variant={statusBadge.variant}>{statusBadge.label}</Badge>
                  </div>
                  <p className="text-tg-muted text-xs mb-1">
                    {FORMAT_LABELS[tournament.format] ?? tournament.format} · {formatDate(tournament.date)} · {tournament.start_time.slice(0, 5)}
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
            <p className="text-tg-text font-bold text-sm mb-1">Пока нет открытых турниров</p>
            <p className="text-tg-muted text-xs mb-3">
              {canCreateTournament ? 'Создай первый турнир или зайди в раздел турниров' : 'Следи за новыми турнирами в разделе турниров'}
            </p>
            {canCreateTournament && (
              <button
                onClick={() => navigate('/tournaments/create')}
                className="bg-tg-accent text-tg-btn-text text-xs font-bold px-3 py-1.5 rounded-full active:opacity-70"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Waves className="h-3.5 w-3.5" strokeWidth={2} />
                  Создать турнир
                </span>
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
