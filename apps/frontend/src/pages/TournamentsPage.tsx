import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { createPortal } from 'react-dom'
import { EllipsisVertical, KeyRound, Plus, X } from 'lucide-react'
import { tournamentsApi, usersApi, type Tournament } from '@/lib/api'
import { TournamentListCard, TournamentListCardSkeleton } from '@/components/tournaments/TournamentListCard'
import { ChampionsRibbon } from '@/components/tournaments/ChampionsRibbon'
import { cn } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { tr } from '@/i18n'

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

function EmptyState({ title }: { title: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center px-4">
      <div className="h-12 w-12 mb-4 rounded-full border border-tg-border/60 opacity-60" />
      <p className="text-tg-text font-bold mb-1">{title}</p>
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
  const [contentTopPaddingPx, setContentTopPaddingPx] = useState(0)
  const [isEntrySkeletonVisible, setIsEntrySkeletonVisible] = useState(true)
  const queryClient = useQueryClient()
  const headerCollapseProgress = Math.min(headerScrollTop / 72, 1)
  const stickyTopPx = Math.max(0, contentTopPaddingPx * (1 - headerCollapseProgress))
  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 60_000,
  })

  const { data: tournaments, isLoading } = useQuery({
    queryKey: ['tournaments', 'all-for-tabs'],
    queryFn: () => tournamentsApi.list(true),
    staleTime: 12_000,
    refetchInterval: 12_000,
    refetchIntervalInBackground: false,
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
      // "In progress or upcoming": ignore the date when the tournament is
      // still draft/registration/active — a tournament you're playing right
      // now shouldn't disappear from the list the moment its date passes.
      const isOngoing = t.status === 'draft' || t.status === 'registration' || t.status === 'active'
      const isUpcomingOrLive = isOngoing || t.date >= todayYmd
      if (tab === 'my') return t.organizer.id === me.id && isUpcomingOrLive
      if (tab === 'participating') {
        return (t.participants?.some((p) => p.user.id === me.id) ?? false)
          && isUpcomingOrLive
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
      items.push({ key: 'my', label: tr('Мои') })
    }
    items.push({ key: 'open', label: tr('Открыта запись') })
    items.push({ key: 'participating', label: tr('Я участвую') })
    return items
  }, [canSeeMyTab])

  function handleDeleteTournament(tournament: Tournament) {
    const ok = window.confirm(tr('Удалить турнир «{title}» навсегда?', { title: tournament.title }))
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
    const timer = window.setTimeout(() => setIsEntrySkeletonVisible(false), 220)
    return () => window.clearTimeout(timer)
  }, [])

  useEffect(() => {
    const styles = getComputedStyle(document.documentElement)
    const tgSecondary = styles.getPropertyValue('--tg-theme-secondary-bg-color').trim()
      || styles.getPropertyValue('--tg-secondary').trim()
      || '#1a1d24'
    setStickyHeaderBg(withAlpha(tgSecondary, 0.78))
    const topPaddingRaw = styles.getPropertyValue('--tg-content-top-padding').trim()
    const parsedTopPadding = Number.parseFloat(topPaddingRaw)
    setContentTopPaddingPx(Number.isFinite(parsedTopPadding) ? parsedTopPadding : 0)

  }, [])

  useEffect(() => {
    if (!tabItems.some((item) => item.key === tab)) {
      setTab(tabItems[0]?.key ?? 'open')
    }
  }, [tabItems, tab])

  const shouldShowSkeleton = isLoading || isEntrySkeletonVisible

  return (
    <div>
      <div
        ref={stickyHeaderRef}
        className={cn(
          'fixed z-[100] w-full max-w-md backdrop-blur-md',
          isHeaderScrolled && 'shadow-[0_6px_20px_rgba(0,0,0,0.14)]',
        )}
        style={{
          top: `${stickyTopPx}px`,
          left: '50%',
          transform: 'translateX(-50%)',
          backgroundColor: isHeaderScrolled ? stickyHeaderBg : 'transparent',
          borderColor: 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
        }}
      >
        <div
          className={cn(
            'px-4 pt-0 transition-[padding] duration-200',
            headerCollapseProgress > 0.98 ? 'pb-0' : 'pb-2',
          )}
        >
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
              <p className="bloom-title text-tg-text font-semibold text-[35px] leading-[1.14] inline-flex items-center gap-2">
                {tr('Турниры')}
              </p>
              {isBloom && canCreateTournament && (
                <button
                  onClick={() => navigate('/tournaments/create')}
                  className="ml-auto mr-2 w-11 h-11 rounded-full border-[1.5px] border-[#6E3A4C] text-tg-text inline-flex items-center justify-center active:opacity-70"
                  aria-label={tr('Создать турнир')}
                >
                  <Plus className="h-5 w-5" strokeWidth={2.2} />
                </button>
              )}
              <button
                onClick={() => setActionsOpen((prev) => !prev)}
                className={isBloom ? 'w-11 h-11 rounded-full border-[1.5px] border-[#6E3A4C] inline-flex items-center justify-center text-tg-text active:opacity-70' : 'w-9 h-9 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70'}
                aria-label={tr('Действия')}
              >
                <EllipsisVertical className="h-4 w-4" strokeWidth={2} />
              </button>
            </div>

            {actionsOpen && (
              <>
                <button
                  aria-label={tr('Закрыть меню действий')}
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
                      {tr('Создать')}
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
                    {tr('Войти по коду турнира')}
                  </button>
                </div>
              </>
            )}
          </div>

          {/* Filter */}
          <div
            className={cn(
              'flex items-center gap-5 transition-[padding,margin] duration-200',
              headerCollapseProgress > 0.98 ? 'py-1 mb-0' : 'mb-2',
            )}
          >
            {tabItems.map((item) => (
              <button
                key={item.key}
                onClick={() => setTab(item.key)}
                className={cn(
                  'text-base font-semibold pb-1 border-b-2 transition-colors',
                  tab === item.key
                    ? 'text-tg-accent border-tg-accent'
                    : 'text-tg-text/75 border-transparent',
                )}
              >
                {tr(item.label)}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div style={{ height: stickyHeaderHeight }} />

      {shouldShowSkeleton ? (
        <div className="px-4 pt-1 pb-4 flex flex-col">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index}>
              <TournamentListCardSkeleton chatList />
              {index < 3 && <div className="mx-1 my-2 border-t border-[rgba(142,142,147,0.3)]" />}
            </div>
          ))}
        </div>
      ) : visibleTournaments.length > 0 ? (
        <div className="px-4 pt-1 pb-4 flex flex-col">
          {visibleTournaments.map((t, index) => (
            <div key={t.id}>
              <TournamentListCard
                t={t}
                chatList={!isBloom}
                canDelete={Boolean(me && t.organizer.id === me.id && ['draft', 'cancelled'].includes(t.status))}
                deleting={deletingTournamentId === t.id}
                onDelete={handleDeleteTournament}
                isParticipating={!!me && (t.participants?.some((p) => p.user.id === me.id && p.status !== 'waitlisted') ?? false)}
              />
              {index < visibleTournaments.length - 1 && (
                <div className={isBloom ? 'h-3' : 'mx-1 my-2 border-t border-[rgba(142,142,147,0.3)]'} />
              )}
            </div>
          ))}
        </div>
      ) : tab === 'open' ? (
        <div className="pt-1">
          <EmptyState title={tr('Нет доступных турниров')} />
        </div>
      ) : (
        <div className="pt-1">
          <EmptyState title={tr('Нет турниров')} />
        </div>
      )}

      <ChampionsRibbon />

      {showJoin && createPortal(
        <div className="fixed inset-0 z-[220] flex items-end sm:items-center justify-center p-4">
          <button
            aria-label={tr('Закрыть')}
            className="absolute inset-0 bg-black/60"
            onClick={() => setShowJoin(false)}
          />

          <div className="relative w-full max-w-md bg-tg-card border border-tg-border rounded-tg p-4">
            <div className="mb-3 flex items-start justify-between gap-3">
              <div>
                <p className="text-tg-text text-base font-bold">{tr('Войти по коду турнира')}</p>
                <p className="ui-text-secondary mt-0.5">{tr('Введите 8 символов')}</p>
              </div>
              <button
                onClick={() => setShowJoin(false)}
                className="text-tg-muted active:opacity-70"
                aria-label={tr('Закрыть')}
              >
                <X className="h-4 w-4" strokeWidth={2} />
              </button>
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                value={joinCode}
                onChange={e => setJoinCode(e.target.value.toUpperCase())}
                placeholder={tr('Код турнира (8 символов)')}
                maxLength={8}
                className="flex-1 bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 tracking-widest font-bold"
              />
              <button
                onClick={() => join()}
                disabled={joinCode.length !== 8 || isJoining}
                className="bg-tg-accent text-tg-btn-text text-sm font-bold px-4 py-2 rounded-tg-sm active:opacity-70 disabled:opacity-50"
              >
                {isJoining ? '...' : tr('Войти')}
              </button>
            </div>
          </div>
        </div>,
        document.body,
      )}
    </div>
  )
}
