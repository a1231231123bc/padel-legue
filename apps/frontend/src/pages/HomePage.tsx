import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CalendarDays, CircleDot, MapPin, Trophy } from 'lucide-react'
import { isBloom } from '@/lib/theme'
import { BloomCard } from '@/components/bloom/Ornaments'
import { XmasArt } from '@/components/bloom/XmasScene'
import { useIsXmas } from '@/lib/skin'
import { tournamentsApi, usersApi } from '@/lib/api'
import { getTgUser } from '@/lib/telegram'
import { TournamentListCard, TournamentListCardSkeleton } from '@/components/tournaments/TournamentListCard'
import { Avatar } from '@/components/ui/Avatar'
import { formatLabel } from '@/pages/tournament-detail/utils'
import { cn } from '@/lib/utils'
import { tr } from '@/i18n'

function formatCountdown(ms: number): string {
  if (ms <= 0) return tr('сейчас')

  const totalSeconds = Math.floor(ms / 1000)
  const days = Math.floor(totalSeconds / 86400)
  const hours = Math.floor((totalSeconds % 86400) / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)

  if (days > 0) return tr('{d}д {h}ч {m}м', { d: days, h: hours, m: minutes })
  if (hours > 0) return tr('{h}ч {m}м', { h: hours, m: minutes })
  return tr('{m}м', { m: minutes })
}

function tournamentTimestamp(date: string, startTime: string): number {
  const normalizedTime = startTime?.length >= 5 ? startTime.slice(0, 5) : '00:00'
  const timestamp = new Date(`${date}T${normalizedTime}:00`).getTime()
  return Number.isNaN(timestamp) ? Number.MAX_SAFE_INTEGER : timestamp
}

export function HomePage() {
  const navigate = useNavigate()
  const isXmas = useIsXmas()
  const tgUser = getTgUser()
  const [nowMs, setNowMs] = useState(Date.now())

  const { data: user } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })

  const { data: tournaments, isLoading } = useQuery({
    queryKey: ['tournaments', 'home'],
    queryFn: () => tournamentsApi.list(true),
    staleTime: 12_000,
    refetchInterval: 12_000,
    refetchIntervalInBackground: false,
  })

  const firstName = user?.first_name || tgUser?.first_name || tr('Игрок')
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

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNowMs(Date.now())
    }, 1000)
    return () => window.clearInterval(timer)
  }, [])

  const nextTournamentCountdown = useMemo(() => {
    if (!myNextTournament) return null
    const targetTime = tournamentTimestamp(myNextTournament.date, myNextTournament.start_time)
    return formatCountdown(targetTime - nowMs)
  }, [myNextTournament, nowMs])

  return (
    <div className="flex flex-col min-h-full">
      <div className="flex items-start justify-between gap-3 px-4 pt-4 pb-3">
        <div className="min-w-0">
          <p className={isBloom ? 'text-[11px] tracking-[0.18em] uppercase font-semibold text-tg-muted' : 'ui-text-secondary'}>{tr('Добро пожаловать')}</p>
          <div className={isBloom ? 'mt-1.5 flex items-center min-w-0' : 'mt-1 flex items-center min-w-0'}>
            <p className={isBloom ? 'text-tg-text font-semibold text-[26px] leading-none truncate' : 'text-tg-text font-extrabold text-2xl leading-none truncate'}>{displayName}</p>
          </div>
        </div>
        <button onClick={() => navigate('/profile')} className="active:opacity-70 self-stretch">
          <div className="relative h-full min-h-[48px]">
            <Avatar firstName={firstName} lastName={lastName} photoUrl={photoUrl} size="md" className="w-12 h-12" />
            <span className="absolute -right-1.5 -bottom-1.5 h-5 min-w-5 px-1 rounded-full bg-tg-accent text-tg-btn-text text-[10px] font-bold leading-none inline-flex items-center justify-center border border-tg-bg">
              {playerLevel}
            </span>
          </div>
        </button>
      </div>

      {myNextTournament && isBloom ? (
        <button
          onClick={() => navigate(`/tournaments/${myNextTournament.id}`)}
          className="mx-4 mt-4 mb-6 text-left active:opacity-80"
        >
          <BloomCard label={tr('Мой следующий турнир')}>
            {isXmas && <XmasArt name="tower" style={{ right: 4, bottom: 57, height: 126 }} />}
            <p className={cn('text-tg-text font-semibold text-[19px] leading-tight', isXmas && 'pr-[72px]')}>{myNextTournament.title}</p>
            {myNextTournament.venue_name && (
              <p className={cn('mt-2 flex items-center gap-2 text-[14px] text-tg-muted', isXmas && 'pr-[72px]')}>
                <MapPin className="h-4 w-4 flex-shrink-0" strokeWidth={1.7} />
                <span className="truncate">{myNextTournament.venue_name}</span>
              </p>
            )}
            <p className={cn('mt-1.5 flex items-center gap-2 text-[14px] text-tg-muted', isXmas && 'pr-[72px]')}>
              <CalendarDays className="h-4 w-4 flex-shrink-0" strokeWidth={1.7} />
              <span>
                {myNextTournament.date.split('-').reverse().join('.')} · {myNextTournament.start_time.slice(0, 5)} · {formatLabel(myNextTournament)}
              </span>
            </p>
            <div className="mt-3 pt-3 border-t border-tg-border flex items-baseline justify-between">
              <span className="text-[12px] text-tg-muted">{tr('До старта')}</span>
              <span className="text-[20px] font-medium text-tg-accent tabular-nums">{nextTournamentCountdown}</span>
            </div>
          </BloomCard>
        </button>
      ) : myNextTournament ? (
        <button
          onClick={() => navigate(`/tournaments/${myNextTournament.id}`)}
          className="mx-4 mt-4 mb-8 rounded-tg p-px bg-[linear-gradient(135deg,var(--brand-accent-primary),var(--brand-accent-secondary))] text-left active:opacity-80"
        >
          <div className="relative overflow-hidden rounded-[15px] p-4 bg-tg-bg">
            <Trophy
              className="absolute z-0 pointer-events-none right-[-20px] top-1/2 -translate-y-1/2 h-[120%] w-auto text-[var(--brand-accent-primary)]"
              style={{ opacity: 0.08 }}
              strokeWidth={1.6}
              aria-hidden
            />
            <div className="relative z-10 flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2">
                <p className="ui-label">{tr('Мой следующий турнир')}</p>
                <p className="text-sm font-extrabold text-tg-accent whitespace-nowrap">
                  {tr('через {time}', { time: nextTournamentCountdown ?? '' })}
                </p>
              </div>
              <p className="text-tg-text font-extrabold text-base leading-tight">{myNextTournament.title}</p>
              {myNextTournament.venue_name && (
                <p className="text-[16px] leading-snug text-tg-muted w-full">
                  <span className="truncate">{myNextTournament.venue_name}</span>
                </p>
              )}
              <div className="text-[16px] leading-snug text-tg-text inline-flex items-center">
                <span>{formatLabel(myNextTournament)}</span>
                <span className="text-[14px] leading-none opacity-80 mx-1">•</span>
                <span>{myNextTournament.min_level}/{myNextTournament.max_level}</span>
              </div>
            </div>
          </div>
        </button>
      ) : (
        <div className={cn('mx-4 mt-8 mb-8 rounded-tg bg-tg-card border border-tg-border p-4 relative', isXmas ? 'xmas-night mt-14' : 'overflow-hidden')}>
          {isXmas ? (
            <>
              <XmasArt name="skyline" className="left-0 bottom-0 w-full rounded-b-[15px]" />
              <XmasArt name="tower" style={{ right: 4, bottom: 0, height: 148 }} />
            </>
          ) : (
            <Trophy className="absolute right-4 top-1/2 -translate-y-1/2 h-12 w-12 opacity-20 text-tg-text" strokeWidth={1.75} />
          )}
          <p className="relative ui-text-secondary font-semibold mb-1">{tr('Турнирная платформа')}</p>
          <p className={cn('relative text-tg-text font-extrabold text-lg leading-tight', isXmas ? 'max-w-[72%]' : 'max-w-[80%]')}>
            {tr('Играй турниры — создавай и присоединяйся')}
          </p>
        </div>
      )}

      <div className="px-4 pb-4">
        <p className={isBloom
          ? 'text-[20px] font-bold text-tg-text mb-3 pb-2.5 border-b border-tg-border flex items-center justify-between'
          : 'text-[18px] font-semibold text-tg-text mb-3'}
        >
          {tr('Ближайшие турниры')}
          {isBloom && <CircleDot className="h-5 w-5 text-tg-text" strokeWidth={1.8} />}
        </p>
        {isLoading ? (
          <div className="flex flex-col">
            {Array.from({ length: 3 }).map((_, index) => (
              <div key={index}>
                <TournamentListCardSkeleton chatList />
                {index < 2 && <div className="mx-1 my-2 border-t border-[rgba(142,142,147,0.3)]" />}
              </div>
            ))}
          </div>
        ) : nearestOpenTournaments.length > 0 ? (
          <div className="flex flex-col">
            {nearestOpenTournaments.slice(0, 5).map((tournament, index, list) => (
              <div key={tournament.id}>
                <TournamentListCard
                t={tournament}
                chatList
                isParticipating={!!user && (tournament.participants?.some((p) => p.user.id === user.id && p.status !== 'waitlisted') ?? false)}
              />
                {index < list.length - 1 && <div className="mx-1 my-2 border-t border-[rgba(142,142,147,0.3)]" />}
              </div>
            ))}
          </div>
        ) : (
          <div className="bg-tg-card rounded-tg-sm p-4 text-center">
            <p className="text-tg-text font-bold text-sm mb-1">{tr('Пока нет открытой регистрации')}</p>
            <p className="ui-text-secondary">{tr('Следи за обновлениями в разделе турниров')}</p>
          </div>
        )}
        {nearestOpenTournaments.length > 0 && (
          <button
            type="button"
            onClick={() => navigate('/tournaments')}
            className="mt-3 w-full rounded-tg-sm bg-transparent px-4 py-2.5 text-sm font-semibold text-tg-accent active:opacity-70"
          >
            {isBloom ? tr('Все турниры') + ' →' : tr('Все турниры')}
          </button>
        )}
      </div>
    </div>
  )
}
