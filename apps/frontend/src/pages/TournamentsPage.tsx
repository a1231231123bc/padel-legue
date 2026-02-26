import { useMemo, useState, type TouchEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Circle, EllipsisVertical, KeyRound, MapPin, Plus, Trash2, Trophy, Volleyball, X } from 'lucide-react'
import { tournamentsApi, usersApi, type Tournament } from '@/lib/api'
import { Avatar } from '@/components/ui/Avatar'
import { Badge } from '@/components/ui/Badge'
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

const STATUS_BADGE: Record<string, { label: string; variant: 'statusDraft' | 'statusRegistration' | 'statusActive' | 'statusCompleted' | 'statusCancelled' }> = {
  draft: { label: 'Черновик', variant: 'statusDraft' },
  registration: { label: 'Регистрация', variant: 'statusRegistration' },
  active: { label: 'Идёт', variant: 'statusActive' },
  completed: { label: 'Завершён', variant: 'statusCompleted' },
  cancelled: { label: 'Отменён', variant: 'statusCancelled' },
}

const MAX_SWIPE_REVEAL = 92
const SWIPE_OPEN_THRESHOLD = 56
const SWIPE_DRAG_THRESHOLD = 12

function TournamentCard(
  { t, canDelete, deleting, onDelete }:
  { t: Tournament; canDelete: boolean; deleting: boolean; onDelete: (t: Tournament) => void }
) {
  const navigate = useNavigate()
  const sb = STATUS_BADGE[t.status] ?? STATUS_BADGE.draft
  const spotsLeft = t.max_participants - t.participant_count
  const isFull = spotsLeft <= 0
  const [translateX, setTranslateX] = useState(0)
  const [startX, setStartX] = useState<number | null>(null)
  const [startOffset, setStartOffset] = useState(0)
  const [isDragging, setIsDragging] = useState(false)
  const [hasDragged, setHasDragged] = useState(false)

  function handleTouchStart(event: TouchEvent<HTMLDivElement>) {
    if (!canDelete) return
    const x = event.touches[0]?.clientX
    if (typeof x !== 'number') return
    setStartX(x)
    setStartOffset(translateX)
    setIsDragging(true)
    setHasDragged(false)
  }

  function handleTouchMove(event: TouchEvent<HTMLDivElement>) {
    if (!canDelete || !isDragging || startX === null) return
    const x = event.touches[0]?.clientX
    if (typeof x !== 'number') return
    const delta = x - startX
    const next = Math.max(-MAX_SWIPE_REVEAL, Math.min(0, startOffset + delta))
    if (Math.abs(next - startOffset) > SWIPE_DRAG_THRESHOLD) setHasDragged(true)
    setTranslateX(next)
  }

  function handleTouchEnd() {
    if (!canDelete || !isDragging) return
    setIsDragging(false)
    setStartX(null)
    const shouldOpen = Math.abs(translateX) > SWIPE_OPEN_THRESHOLD
    setTranslateX(shouldOpen ? -MAX_SWIPE_REVEAL : 0)
  }

  function handleCardClick() {
    if (hasDragged) {
      setHasDragged(false)
      return
    }
    if (translateX !== 0) {
      setTranslateX(0)
      return
    }
    navigate(`/tournaments/${t.id}`)
  }

  return (
    <div className="relative rounded-tg overflow-hidden">
      {canDelete && (
        <div className="absolute inset-y-0 right-0 w-[92px] rounded-tg bg-red-500/15 border border-red-500/35 flex items-center justify-center">
          <button
            onClick={(event) => {
              event.stopPropagation()
              onDelete(t)
            }}
            disabled={deleting}
            className="inline-flex flex-col items-center gap-1 text-red-300 active:opacity-70 disabled:opacity-50"
            aria-label="Удалить турнир"
          >
            <Trash2 className="h-4 w-4" strokeWidth={2} />
            <span className="text-[10px] font-bold">{deleting ? '...' : 'Удалить'}</span>
          </button>
        </div>
      )}

      <div
        className={cn(
          'bg-tg-card rounded-tg p-4 cursor-pointer active:opacity-80 transition-opacity',
          !isDragging && 'transition-transform duration-200',
        )}
        style={{ transform: `translateX(${canDelete ? translateX : 0}px)` }}
        onClick={handleCardClick}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleTouchEnd}
        onTouchCancel={handleTouchEnd}
      >
        <div className="flex items-start justify-between gap-2 mb-1">
          <p className="text-tg-text font-extrabold text-base leading-tight flex-1">{t.title}</p>
          <Badge variant={sb.variant}>{sb.label}</Badge>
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
        <span className="text-xs text-tg-muted">
          Уровень: {t.min_level} - {t.max_level}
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
  const [tab, setTab] = useState<'my' | 'participating' | 'open'>('my')
  const [joinCode, setJoinCode] = useState('')
  const [showJoin, setShowJoin] = useState(false)
  const [actionsOpen, setActionsOpen] = useState(false)
  const [deletingTournamentId, setDeletingTournamentId] = useState<number | null>(null)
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

  const todayYmd = useMemo(() => {
    const now = new Date()
    const year = now.getFullYear()
    const month = String(now.getMonth() + 1).padStart(2, '0')
    const day = String(now.getDate()).padStart(2, '0')
    return `${year}-${month}-${day}`
  }, [])

  const visibleTournaments = useMemo(() => {
    if (!tournaments) return []

    const filtered = tournaments.filter((t) => {
      if (tab === 'open') return t.status === 'registration'
      if (!me) return false
      if (tab === 'my') return t.organizer.id === me.id && t.date >= todayYmd
      if (tab === 'participating') {
        return (t.participants?.some((p) => p.user.id === me.id) ?? false)
          && t.date >= todayYmd
          && t.status !== 'cancelled'
      }
      return false
    })

    return sortByNearestFuture(filtered)
  }, [tournaments, tab, me, todayYmd])

  const { mutate: join, isPending: isJoining } = useMutation({
    mutationFn: () => tournamentsApi.join(joinCode.trim().toUpperCase()),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      setShowJoin(false)
      setJoinCode('')
      navigate(`/tournaments/${t.id}`)
    },
  })
  const { mutate: deleteTournament } = useMutation({
    mutationFn: (tournamentId: number) => tournamentsApi.delete(tournamentId),
    onMutate: (tournamentId) => {
      setDeletingTournamentId(tournamentId)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
    onSettled: () => {
      setDeletingTournamentId(null)
    },
  })

  const canCreateTournament = me
    ? (me.role === 'admin' || me.role === 'superadmin' || (me.role === 'organizer' && me.organizer_approved))
    : false

  function handleDeleteTournament(tournament: Tournament) {
    const ok = window.confirm(`Удалить турнир "${tournament.title}" навсегда?`)
    if (!ok) return
    deleteTournament(tournament.id)
  }

  return (
    <div>
      <div className="sticky top-0 z-20 border-b border-tg-border bg-tg-bg/85 backdrop-blur-md">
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
                      className="w-full rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70 inline-flex items-center gap-2"
                    >
                      <Plus className="h-4 w-4 text-tg-muted" strokeWidth={2} />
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
          <div className="mb-3 flex gap-1 rounded-full border border-tg-border bg-tg-secondary/60 p-1 backdrop-blur-md">
            {[
              { key: 'my' as const, label: 'Мои' },
              { key: 'participating' as const, label: 'Я учавствую' },
              { key: 'open' as const, label: 'Открыта запись' },
            ].map((item) => (
              <button
                key={item.key}
                onClick={() => setTab(item.key)}
                className={cn(
                  'flex-1 text-xs font-bold px-3.5 py-1.5 rounded-full border transition-colors text-tg-text',
                  tab === item.key
                    ? 'bg-tg-secondary border-tg-border'
                    : 'border-tg-border/70 bg-transparent opacity-75',
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {isLoading ? (
        <PageSpinner />
      ) : visibleTournaments.length > 0 ? (
        <div className="px-4 pb-4 flex flex-col gap-3">
          {visibleTournaments.map(t => (
            <TournamentCard
              key={t.id}
              t={t}
              canDelete={Boolean(me && t.organizer.id === me.id && ['draft', 'cancelled'].includes(t.status))}
              deleting={deletingTournamentId === t.id}
              onDelete={handleDeleteTournament}
            />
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
