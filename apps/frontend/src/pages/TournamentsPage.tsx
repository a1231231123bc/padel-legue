import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Circle, KeyRound, MapPin, Plus, Trophy, Volleyball, X } from 'lucide-react'
import { tournamentsApi, usersApi, type Tournament } from '@/lib/api'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, formatDate } from '@/lib/utils'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
}

const STATUS_BADGE: Record<string, { label: string }> = {
  draft: { label: 'Черновик' },
  registration: { label: 'Регистрация' },
  active: { label: 'Идёт' },
  completed: { label: 'Завершён' },
  cancelled: { label: 'Отменён' },
}

function TournamentCard({ t }: { t: Tournament }) {
  const navigate = useNavigate()
  const sb = STATUS_BADGE[t.status] ?? STATUS_BADGE.draft
  const spotsLeft = t.max_participants - t.participant_count
  const isFull = spotsLeft <= 0

  return (
    <div
      className="bg-tg-card rounded-tg p-4 cursor-pointer active:opacity-80 transition-opacity"
      onClick={() => navigate(`/tournaments/${t.id}`)}
    >
      <div className="flex items-start justify-between gap-2 mb-1">
        <p className="text-tg-text font-extrabold text-base leading-tight flex-1">{t.title}</p>
        <span className="text-[11px] text-tg-muted">{sb.label}</span>
      </div>
      {t.venue_name && (
        <p className="text-xs text-tg-muted mb-2 inline-flex items-center gap-1.5">
          <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
          {t.venue_name}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2 mb-3">
        <span className="text-xs bg-white/5 text-tg-muted rounded-full px-2.5 py-0.5">
          {FORMAT_LABELS[t.format] ?? t.format}
        </span>
        <span className="text-xs text-tg-muted inline-flex items-center gap-1">
          <CalendarDays className="h-3.5 w-3.5" strokeWidth={2} />
          {formatDate(t.date)}
        </span>
        <Circle className="h-1.5 w-1.5 text-tg-muted/60 fill-current" />
        <span className="text-xs text-tg-muted inline-flex items-center gap-1">
          <Volleyball className="h-3.5 w-3.5" strokeWidth={2} />
          {t.courts_count} {t.courts_count === 1 ? 'корт' : 'корта'}
        </span>
      </div>

      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <div className="flex -space-x-1">
            {t.participants && t.participants.length > 0 ? (
              t.participants.slice(0, 5).map((participant) => (
                <Avatar
                  key={participant.id}
                  firstName={participant.user.first_name}
                  lastName={participant.user.last_name}
                  photoUrl={participant.user.photo_url}
                  size="sm"
                  className="border border-tg-secondary"
                />
              ))
            ) : (
              Array.from({ length: Math.min(t.participant_count, 5) }).map((_, i) => (
                <div key={i} className="w-5 h-5 rounded-full bg-tg-accent2/60 border border-tg-secondary" />
              ))
            )}
          </div>
          <span className="text-tg-muted text-xs">
            {t.participant_count}/{t.max_participants} игроков
          </span>
        </div>
        {t.status === 'registration' && (
          <span className={cn('text-xs font-bold', isFull ? 'text-red-400' : 'text-tg-accent')}>
            {isFull ? 'Мест нет' : `${spotsLeft} мест`}
          </span>
        )}
      </div>
    </div>
  )
}

export function TournamentsPage() {
  const navigate = useNavigate()
  const [tab, setTab] = useState<'open' | 'all' | 'draft'>('open')
  const [joinCode, setJoinCode] = useState('')
  const [showJoin, setShowJoin] = useState(false)
  const queryClient = useQueryClient()
  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 60_000,
  })

  const fetchAll = tab === 'all' || tab === 'draft'
  const { data: tournaments, isLoading } = useQuery({
    queryKey: ['tournaments', tab],
    queryFn: () => tournamentsApi.list(fetchAll),
    staleTime: 30_000,
  })
  const visibleTournaments = tab === 'draft'
    ? tournaments?.filter((t) => t.status === 'draft')
    : tournaments

  const { mutate: join, isPending: isJoining } = useMutation({
    mutationFn: () => tournamentsApi.join(joinCode.trim().toUpperCase()),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      setShowJoin(false)
      setJoinCode('')
      navigate(`/tournaments/${t.id}`)
    },
  })

  const canCreateTournament = me
    ? (me.role === 'admin' || me.role === 'superadmin' || (me.role === 'organizer' && me.organizer_approved))
    : false

  return (
    <div>
      <div className="px-4 pt-4 pb-2">
        <div className="flex items-center justify-between mb-4">
          <p className="text-tg-text font-extrabold text-lg inline-flex items-center gap-2">
            Турниры <Trophy className="h-5 w-5" strokeWidth={2.2} />
          </p>
          {canCreateTournament && (
            <button
              onClick={() => navigate('/tournaments/create')}
              className="bg-tg-accent text-tg-btn-text text-xs font-bold px-3 py-1.5 rounded-full active:opacity-70"
            >
              <span className="inline-flex items-center gap-1"><Plus className="h-3.5 w-3.5" />Создать</span>
            </button>
          )}
        </div>

        {/* Join by code */}
        {showJoin ? (
          <div className="flex gap-2 mb-4">
            <input
              autoFocus
              type="text"
              value={joinCode}
              onChange={e => setJoinCode(e.target.value.toUpperCase())}
              placeholder="Код турнира (8 символов)"
              maxLength={8}
              className="flex-1 bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 tracking-widest font-bold"
            />
            <button
              onClick={() => join()}
              disabled={joinCode.length !== 8 || isJoining}
              className="bg-tg-accent text-tg-btn-text text-sm font-bold px-4 py-2 rounded-tg-sm active:opacity-70 disabled:opacity-50"
            >
              {isJoining ? '...' : 'Войти'}
            </button>
            <button onClick={() => setShowJoin(false)} className="text-tg-muted text-sm px-2" aria-label="Закрыть">
              <X className="h-4 w-4" strokeWidth={2} />
            </button>
          </div>
        ) : (
          <button
            onClick={() => setShowJoin(true)}
            className="w-full border border-tg-border text-tg-muted text-sm py-2 rounded-tg-sm mb-4 active:opacity-70"
          >
            <span className="inline-flex items-center gap-2">
              <KeyRound className="h-4 w-4" strokeWidth={2} />
              Войти по коду турнира
            </span>
          </button>
        )}

        {/* Filter */}
        <div className="mb-3 bg-tg-card border border-tg-border rounded-full p-1 flex gap-1">
          {[
            { key: 'open' as const, label: 'Открытые' },
            { key: 'draft' as const, label: 'Запланированные' },
            { key: 'all' as const, label: 'Все' },
          ].map((item) => (
            <button
              key={item.key}
              onClick={() => setTab(item.key)}
              className={cn(
                'flex-1 text-xs font-bold px-3.5 py-1.5 rounded-full transition-colors',
                tab === item.key ? 'bg-tg-secondary text-tg-text' : 'text-tg-muted',
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <PageSpinner />
      ) : visibleTournaments && visibleTournaments.length > 0 ? (
        <div className="px-4 pb-4 flex flex-col gap-3">
          {visibleTournaments.map(t => (
            <TournamentCard key={t.id} t={t} />
          ))}
        </div>
      ) : (
        <div className="flex flex-col items-center justify-center py-16 text-center px-4">
          <Trophy className="h-12 w-12 mb-4 opacity-40 text-tg-muted" strokeWidth={1.75} />
          <p className="text-tg-text font-bold mb-1">Нет турниров</p>
          <p className="text-tg-muted text-sm">
            {canCreateTournament ? 'Создай первый или войди по коду' : 'Войди по коду турнира'}
          </p>
        </div>
      )}
    </div>
  )
}
