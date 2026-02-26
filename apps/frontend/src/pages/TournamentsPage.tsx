import { useEffect, useMemo, useRef, useState, type TouchEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { EllipsisVertical, KeyRound, MapPin, Plus, Trash2, Trophy, X } from 'lucide-react'
import { tournamentsApi, usersApi, type Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
}

const MAX_SWIPE_REVEAL = 92
const SWIPE_OPEN_THRESHOLD = 56
const SWIPE_DRAG_THRESHOLD = 12

function withAlpha(color: string, alpha: number): string {
  const value = color.trim()

  if (value.startsWith('#')) {
    const hex = value.slice(1)
    const normalized = hex.length === 3
      ? hex.split('').map((ch) => ch + ch).join('')
      : hex
    if (normalized.length === 6) {
      const r = parseInt(normalized.slice(0, 2), 16)
      const g = parseInt(normalized.slice(2, 4), 16)
      const b = parseInt(normalized.slice(4, 6), 16)
      return `rgba(${r}, ${g}, ${b}, ${alpha})`
    }
  }

  if (value.startsWith('rgb(')) {
    const inner = value.slice(4, -1)
    return `rgba(${inner}, ${alpha})`
  }

  if (value.startsWith('rgba(')) {
    const inner = value.slice(5, -1).split(',').slice(0, 3).join(',')
    return `rgba(${inner}, ${alpha})`
  }

  return `rgba(0, 0, 0, ${alpha})`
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

function formatParticipationPrice(t: Tournament): string {
  const settings = t.format_settings ?? {}
  const rawPrice = settings.participation_price_aed ?? settings.participation_price ?? settings.entry_fee ?? settings.price_per_player ?? settings.price
  if (typeof rawPrice === 'number' && Number.isFinite(rawPrice)) return `${rawPrice} AED`
  if (typeof rawPrice === 'string' && rawPrice.trim()) return rawPrice.trim()
  return ''
}

function slotsTone(spotsLeft: number): string {
  if (spotsLeft <= 1) return 'text-red-400'
  if (spotsLeft <= 4) return 'text-yellow-400'
  return 'text-tg-accent'
}

function TournamentCardSkeleton() {
  return (
    <div
      className="rounded-tg p-4 border animate-pulse min-h-[148px]"
      style={{
        backgroundColor: 'var(--tg-theme-secondary-bg-color, var(--tg-bg))',
        borderColor: 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
      }}
    >
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <div className="h-4 w-32 rounded bg-white/10" />
          <div className="h-4 w-24 rounded bg-white/10" />
        </div>

        <div className="h-5 w-[72%] rounded bg-white/10" />

        <div className="inline-flex items-center gap-1.5 w-full">
          <div className="h-3.5 w-3.5 rounded-full bg-white/10" />
          <div className="h-4 w-[68%] rounded bg-white/10" />
        </div>

        <div className="inline-flex items-center">
          <div className="h-4 w-20 rounded bg-white/10" />
          <div className="h-3 w-3 mx-1 rounded-full bg-white/10" />
          <div className="h-4 w-14 rounded bg-white/10" />
        </div>

        <div className="h-5 w-20 rounded bg-white/10" />
      </div>
    </div>
  )
}

function EmptyState({ title }: { title: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center px-4">
      <Trophy className="h-12 w-12 mb-4 opacity-40 text-tg-muted" strokeWidth={1.75} />
      <p className="text-tg-text font-bold mb-1">{title}</p>
    </div>
  )
}

function TournamentCard(
  { t, canDelete, deleting, onDelete }:
  { t: Tournament; canDelete: boolean; deleting: boolean; onDelete: (t: Tournament) => void }
) {
  const navigate = useNavigate()
  const spotsLeft = Math.max(0, t.max_participants - t.participant_count)
  const priceLabel = formatParticipationPrice(t)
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
          'rounded-tg p-4 min-h-[148px] cursor-pointer active:opacity-80 transition-opacity border',
          !isDragging && 'transition-transform duration-200',
        )}
        style={{
          transform: `translateX(${canDelete ? translateX : 0}px)`,
          backgroundColor: 'var(--tg-theme-secondary-bg-color, var(--tg-bg))',
          borderColor: 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
        }}
        onClick={handleCardClick}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleTouchEnd}
        onTouchCancel={handleTouchEnd}
      >
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold text-tg-accent">{formatMetaDateTime(t.date, t.start_time)}</p>
            {t.status === 'active' ? (
              <span
                className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-yellow-400/20"
                style={{ color: 'var(--tg-theme-text-color, #111)' }}
              >
                Активен
              </span>
            ) : t.status === 'completed' ? (
              <span
                className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-black/5 dark:bg-white/10"
                style={{ color: 'var(--tg-theme-text-color, #111)' }}
              >
                Завершен
              </span>
            ) : t.status !== 'draft' && (
              <p className={cn('text-xs font-semibold', spotsLeft > 0 ? slotsTone(spotsLeft) : 'text-red-400')}>
                {spotsLeft > 0 ? `Осталось ${spotsLeft} мест` : 'Мест нет'}
              </p>
            )}
          </div>

          <p className="text-tg-text font-extrabold text-base leading-tight">{t.title}</p>

          {t.venue_name && (
            <p className="text-xs text-tg-muted inline-flex items-center gap-1.5 w-full">
              <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
              <span className="truncate">{t.venue_name}</span>
            </p>
          )}

          <div className="text-xs text-tg-muted inline-flex items-center">
            <span>{FORMAT_LABELS[t.format] ?? t.format}</span>
            <span className="text-[14px] leading-none opacity-80 mx-1">•</span>
            <span>{t.min_level}/{t.max_level}</span>
          </div>

          {priceLabel && (
            <div className="flex items-end justify-between gap-3">
              <p className="text-sm font-extrabold text-tg-text">{priceLabel}</p>
            </div>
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
  const [tab, setTab] = useState<'my' | 'participating' | 'open'>('open')
  const [joinCode, setJoinCode] = useState('')
  const [showJoin, setShowJoin] = useState(false)
  const [actionsOpen, setActionsOpen] = useState(false)
  const [deletingTournamentId, setDeletingTournamentId] = useState<number | null>(null)
  const stickyHeaderRef = useRef<HTMLDivElement | null>(null)
  const [stickyHeaderHeight, setStickyHeaderHeight] = useState(0)
  const [isHeaderScrolled, setIsHeaderScrolled] = useState(false)
  const [headerScrollTop, setHeaderScrollTop] = useState(0)
  const [stickyHeaderBg, setStickyHeaderBg] = useState('rgba(26, 29, 36, 0.78)')
  const [activeTabBg, setActiveTabBg] = useState('rgba(0, 0, 0, 0.08)')
  const queryClient = useQueryClient()
  const headerCollapseProgress = Math.min(headerScrollTop / 72, 1)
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
  const hasOwnTournaments = Boolean(me && tournaments?.some((t) => t.organizer.id === me.id))
  const canSeeMyTab = canCreateTournament && hasOwnTournaments
  const tabItems = useMemo(() => {
    const items: Array<{ key: 'my' | 'participating' | 'open'; label: string }> = []
    if (canSeeMyTab) {
      items.push({ key: 'my', label: 'Мои' })
    }
    items.push({ key: 'open', label: 'Открыта запись' })
    items.push({ key: 'participating', label: 'Я участвую' })
    return items
  }, [canSeeMyTab])

  function handleDeleteTournament(tournament: Tournament) {
    const ok = window.confirm(`Удалить турнир "${tournament.title}" навсегда?`)
    if (!ok) return
    deleteTournament(tournament.id)
  }

  useEffect(() => {
    const header = stickyHeaderRef.current
    if (!header) return

    const updateHeight = () => setStickyHeaderHeight(header.offsetHeight)
    updateHeight()

    const observer = new ResizeObserver(updateHeight)
    observer.observe(header)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    const scrollRoot = stickyHeaderRef.current?.closest('main')
    const onScroll = () => {
      const mainScrollTop = scrollRoot?.scrollTop ?? 0
      const windowScrollTop = window.scrollY
        || document.documentElement.scrollTop
        || document.body.scrollTop
        || 0
      const nextScrollTop = Math.max(mainScrollTop, windowScrollTop)
      setHeaderScrollTop(nextScrollTop)
      setIsHeaderScrolled(nextScrollTop > 4)
    }

    onScroll()
    scrollRoot?.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      scrollRoot?.removeEventListener('scroll', onScroll)
      window.removeEventListener('scroll', onScroll)
    }
  }, [])

  useEffect(() => {
    if (headerCollapseProgress > 0.98 && actionsOpen) {
      setActionsOpen(false)
    }
  }, [headerCollapseProgress, actionsOpen])

  useEffect(() => {
    const styles = getComputedStyle(document.documentElement)
    const tgSecondary = styles.getPropertyValue('--tg-theme-secondary-bg-color').trim()
      || styles.getPropertyValue('--tg-secondary').trim()
      || '#1a1d24'
    setStickyHeaderBg(withAlpha(tgSecondary, 0.78))

    const tgText = styles.getPropertyValue('--tg-theme-text-color').trim()
      || styles.getPropertyValue('--tg-text').trim()
      || '#000000'
    setActiveTabBg(withAlpha(tgText, 0.1))
  }, [])

  useEffect(() => {
    if (!tabItems.some((item) => item.key === tab)) {
      setTab(tabItems[0]?.key ?? 'open')
    }
  }, [tabItems, tab])

  return (
    <div>
      <div
        ref={stickyHeaderRef}
        className={cn(
          'fixed z-[100] w-full max-w-md backdrop-blur-md',
          isHeaderScrolled && 'shadow-[0_6px_20px_rgba(0,0,0,0.14)]',
        )}
        style={{
          top: 0,
          left: '50%',
          transform: 'translateX(-50%)',
          backgroundColor: isHeaderScrolled ? stickyHeaderBg : 'transparent',
          borderColor: 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
        }}
      >
        <div className="px-4 pt-4 pb-2">
          <div
            className={cn(
              'relative overflow-visible origin-top transition-[opacity,transform,max-height,margin] duration-200 ease-out',
              actionsOpen ? 'z-[140]' : 'z-0',
            )}
            style={{
              opacity: 1 - headerCollapseProgress,
              transform: `translateY(-${headerCollapseProgress * 20}px)`,
              maxHeight: `${Math.max(0, 64 - headerCollapseProgress * 64)}px`,
              marginBottom: `${Math.max(0, 16 - headerCollapseProgress * 16)}px`,
              pointerEvents: headerCollapseProgress > 0.98 ? 'none' : 'auto',
            }}
          >
            <div className="flex items-center justify-between">
              <p className="text-tg-text font-extrabold text-lg inline-flex items-center gap-2">
                Турниры <Trophy className="h-5 w-5" strokeWidth={2.2} />
              </p>
              <button
                onClick={() => setActionsOpen((prev) => !prev)}
                className="w-9 h-9 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70"
                aria-label="Действия"
              >
                <EllipsisVertical className="h-4 w-4" strokeWidth={2} />
              </button>
            </div>

            {actionsOpen && (
              <>
                <button
                  aria-label="Закрыть меню действий"
                  className="fixed inset-0 z-[130]"
                  onClick={() => setActionsOpen(false)}
                />
                <div className="absolute right-0 top-10 z-[150] w-56 bg-tg-card border border-tg-border rounded-tg-sm p-1.5">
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
          <div className="mb-3 flex gap-1 rounded-full border border-[rgba(142,142,147,0.3)] bg-white/10 p-1 backdrop-blur-md">
            {tabItems.map((item) => (
              <button
                key={item.key}
                onClick={() => setTab(item.key)}
                style={tab === item.key ? { backgroundColor: activeTabBg } : undefined}
                className={cn(
                  'flex-1 text-xs font-bold px-3.5 py-1.5 rounded-full transition-colors text-tg-text',
                  tab === item.key
                    ? ''
                    : 'bg-transparent opacity-75',
                )}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div style={{ height: stickyHeaderHeight }} />

      {isLoading ? (
        <div className="px-4 pb-4 flex flex-col gap-3">
          {Array.from({ length: 4 }).map((_, index) => (
            <TournamentCardSkeleton key={index} />
          ))}
        </div>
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
      ) : tab === 'open' ? (
        <EmptyState title="Нет доступных турниров" />
      ) : (
        <EmptyState title="Нет турниров" />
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
                <p className="ui-text-secondary mt-0.5">Введите 8 символов</p>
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
