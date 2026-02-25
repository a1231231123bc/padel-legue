import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Circle, EllipsisVertical, KeyRound, MapPin, Trophy, Volleyball, X } from 'lucide-react'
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

function tournamentTimestamp(t: Tournament): number {
  const fullTime = t.start_time?.length >= 5 ? t.start_time.slice(0, 5) : '00:00'
  const ts = new Date(`${t.date}T${fullTime}:00`).getTime()
  return Number.isNaN(ts) ? Number.MAX_SAFE_INTEGER : ts
}

function sortByNearestFuture(tournaments: Tournament[]): Tournament[] {
  const now = Date.now()
  return [...tournaments].sort((a, b) => {
    const ta = tournamentTimestamp(a)
    const tb = tournamentTimestamp(b)
    const aFuture = ta >= now
    const bFuture = tb >= now

    if (aFuture && !bFuture) return -1
    if (!aFuture && bFuture) return 1
    if (aFuture && bFuture) return ta - tb
    return tb - ta
  })
}

export function TournamentsPage() {
  const navigate = useNavigate()
  const [tab, setTab] = useState<'my' | 'open' | 'draft' | 'all'>('open')
  const [joinCode, setJoinCode] = useState('')
  const [showJoin, setShowJoin] = useState(false)
  const [actionsOpen, setActionsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 60_000,
  })

  const { data: tournaments, isLoading } = useQuery({
    queryKey: ['tournaments', 'all-for-tabs'],
    queryFn: () => tournamentsApi.list(true),
    staleTime: 30_000,
  })

  const hasMyTournaments = useMemo(() => {
    if (!me || !tournaments) return false
    return tournaments.some((t) => (
      t.organizer.id === me.id
      || t.participants?.some((p) => p.user.id === me.id)
    ))
  }, [me, tournaments])

  useEffect(() => {
    if (tab === 'my' && !hasMyTournaments) {
      setTab('open')
    }
  }, [tab, hasMyTournaments])

  const visibleTournaments = useMemo(() => {
    if (!tournaments) return []

    const filtered = tournaments.filter((t) => {
      if (tab === 'draft') return t.status === 'draft'
      if (tab === 'open') return t.status === 'registration' || t.status === 'active'
      if (tab === 'my') {
        if (!me) return false
        return t.organizer.id === me.id || t.participants?.some((p) => p.user.id === me.id)
      }
      return true
    })

    return sortByNearestFuture(filtered)
  }, [tournaments, tab, me])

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
        <div className="relative mb-4">
          <div className="flex items-center justify-between">
            <p className="text-tg-text font-extrabold text-lg inline-flex items-center gap-2">
              Турниры <Trophy className="h-5 w-5" strokeWidth={2.2} />
            </p>
            <button
              onClick={() => setActionsOpen((prev) => !prev)}
              className="w-8 h-8 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70"
              aria-label="Действия"
            >
              <EllipsisVertical className="h-4.5 w-4.5" strokeWidth={2} />
            </button>
          </div>

          {actionsOpen && (
            <>
              <button
                aria-label="Закрыть меню действий"
                className="fixed inset-0 z-20"
                onClick={() => setActionsOpen(false)}
              />
              <div className="absolute right-0 top-10 z-30 w-56 bg-tg-card border border-tg-border rounded-tg-sm p-1.5">
                {canCreateTournament && (
                  <button
                    onClick={() => {
                      setActionsOpen(false)
                      navigate('/tournaments/create')
                    }}
                    className="w-full rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70"
                  >
                    Создать
                  </button>
                )}
                <button
                  onClick={() => {
                    setActionsOpen(false)
                    setShowJoin(true)
                  }}
                  className="w-full rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70 inline-flex items-center gap-2"
                >
                  <KeyRound className="h-4 w-4 text-tg-muted" strokeWidth={2} />
                  Войти по коду турнира
                </button>
              </div>
            </>
          )}
        </div>

        {/* Filter */}
        <div className="mb-3 bg-tg-card border border-tg-border rounded-full p-1 flex gap-1">
          {[
            ...(hasMyTournaments ? [{ key: 'my' as const, label: 'Мои' }] : []),
            { key: 'open' as const, label: 'Открытые' },
            { key: 'draft' as const, label: 'Черновики' },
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
      ) : visibleTournaments.length > 0 ? (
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

      {showJoin && (
        <div className="fixed inset-0 z-40 flex items-end sm:items-center justify-center p-4">
          <button
            aria-label="Закрыть диалог входа по коду"
            className="absolute inset-0 bg-black/60"
            onClick={() => setShowJoin(false)}
          />

          <div className="relative w-full max-w-md bg-tg-card border border-tg-border rounded-tg p-4">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <p className="text-tg-text text-base font-bold">Войти по коду турнира</p>
                <p className="text-tg-muted text-xs mt-0.5">Введите 8 символов</p>
              </div>
              <button
                onClick={() => setShowJoin(false)}
                className="text-tg-muted active:opacity-70"
                aria-label="Закрыть"
              >
                <X className="h-4 w-4" strokeWidth={2} />
              </button>
            </div>

            <div className="flex gap-2">
              <input
                autoFocus
                type="text"
                value={joinCode}
                onChange={e => setJoinCode(e.target.value.toUpperCase())}
                placeholder="Код турнира (8 символов)"
                maxLength={8}
                className="flex-1 bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 tracking-widest font-bold"
              />
              <button
                onClick={() => join()}
                disabled={joinCode.length !== 8 || isJoining}
                className="bg-tg-accent text-tg-btn-text text-sm font-bold px-4 py-2 rounded-tg-sm active:opacity-70 disabled:opacity-50"
              >
                {isJoining ? '...' : 'Войти'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
