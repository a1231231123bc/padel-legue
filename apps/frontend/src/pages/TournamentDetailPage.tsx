import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Ban, CalendarClock, Copy, Flag, Link2, ListChecks, LogOut, MapPin, Medal, Play, Rocket, Users, UserPlus, Volleyball } from 'lucide-react'
import { tournamentsApi, usersApi, type TournamentMatch } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, formatDate } from '@/lib/utils'
import { haptic, shareTournamentInvite } from '@/lib/telegram'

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
const MATCH_STATUS: Record<string, string> = {
  scheduled: 'Запланирован',
  pending_confirmation: 'Ожидает подтверждения',
  completed: 'Завершён',
}

type Tab = 'info' | 'matches' | 'leaderboard'

function MatchCard(
  { match, tournamentId, canManageResults }:
  { match: TournamentMatch; tournamentId: number; canManageResults: boolean }
) {
  const navigate = useNavigate()
  const canSubmit = canManageResults && match.status !== 'completed'

  function teamName(p1: typeof match.team1_player1, p2: typeof match.team1_player2) {
    const n1 = p1 ? p1.first_name : '?'
    const n2 = p2 ? p2.first_name : '?'
    return `${n1} / ${n2}`
  }

  return (
    <div className="bg-tg-card rounded-tg-sm p-3">
      <div className="flex items-center justify-between mb-2">
        <span className="text-tg-muted text-xs">Матч #{match.match_number} · Раунд {match.round}</span>
        <span className={cn('text-xs font-semibold',
          match.status === 'completed' ? 'text-tg-accent' :
          match.status === 'pending_confirmation' ? 'text-yellow-400' : 'text-tg-muted'
        )}>
          {MATCH_STATUS[match.status]}
        </span>
      </div>

      {match.scheduled_time && (
        <p className="text-tg-muted text-xs mb-2 inline-flex items-center gap-1.5">
          <CalendarClock className="h-3.5 w-3.5" strokeWidth={2} />
          {match.scheduled_time.slice(0, 5)}
        </p>
      )}

      <div className="flex items-center gap-2">
        <div className={cn('flex-1 text-center py-2 px-1 rounded-tg-sm text-sm font-bold',
          match.winner_team === 1 ? 'bg-tg-accent/20 text-tg-accent' : 'bg-white/5 text-tg-text'
        )}>
          {teamName(match.team1_player1, match.team1_player2)}
          {match.score_team1 && (
            <p className="text-xs font-normal mt-0.5 text-tg-muted">{match.score_team1}</p>
          )}
        </div>
        <span className="text-tg-muted text-sm font-bold">vs</span>
        <div className={cn('flex-1 text-center py-2 px-1 rounded-tg-sm text-sm font-bold',
          match.winner_team === 2 ? 'bg-tg-accent/20 text-tg-accent' : 'bg-white/5 text-tg-text'
        )}>
          {teamName(match.team2_player1, match.team2_player2)}
          {match.score_team2 && (
            <p className="text-xs font-normal mt-0.5 text-tg-muted">{match.score_team2}</p>
          )}
        </div>
      </div>

      {canSubmit && (
        <button
          onClick={() => navigate(`/tournaments/${tournamentId}/matches/${match.id}/score`)}
          className="w-full mt-2 text-xs font-bold text-tg-accent border border-tg-accent/30 py-1.5 rounded-full active:opacity-70"
        >
          Внести результат
        </button>
      )}
    </div>
  )
}

export function TournamentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<Tab>('info')

  const { data: tournament, isLoading } = useQuery({
    queryKey: ['tournament', id],
    queryFn: () => tournamentsApi.get(Number(id)),
    enabled: !!id,
    staleTime: 15_000,
    refetchInterval: (query) => query.state.data?.status === 'active' ? 15_000 : false,
  })

  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })

  const { mutate: openReg, isPending: isOpening } = useMutation({
    mutationFn: () => tournamentsApi.open(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  const { mutate: start, isPending: isStarting } = useMutation({
    mutationFn: () => tournamentsApi.start(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  const { mutate: join, isPending: isJoining } = useMutation({
    mutationFn: () => tournamentsApi.join(tournament!.entry_code),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })
  const { mutate: leave, isPending: isLeaving } = useMutation({
    mutationFn: () => tournamentsApi.leave(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  const { mutate: cancelTournament, isPending: isCancelling } = useMutation({
    mutationFn: () => tournamentsApi.cancel(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })
  const { mutate: completeTournament, isPending: isCompleting } = useMutation({
    mutationFn: () => tournamentsApi.complete(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })
  const { mutateAsync: replaceParticipant, isPending: isReplacingParticipant } = useMutation({
    mutationFn: ({ userId, payload }: { userId: number; payload: { new_user_id?: number; new_username?: string } }) =>
      tournamentsApi.replaceParticipant(Number(id), userId, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  if (isLoading) return <PageSpinner />
  if (!tournament) return <div className="p-4 text-tg-muted text-sm">Турнир не найден</div>
  const currentTournament = tournament

  const isOrganizer = me?.id === currentTournament.organizer.id
  const isAdmin = me?.role === 'admin' || me?.role === 'superadmin'
  const canModerateParticipants = (isOrganizer || isAdmin)
    && (currentTournament.status === 'draft' || currentTournament.status === 'registration')
  const isParticipant = currentTournament.participants?.some(p => p.user.id === me?.id)
  const isFull = currentTournament.participant_count >= currentTournament.max_participants
  const allMatchesCompleted = (currentTournament.matches?.length ?? 0) > 0
    && currentTournament.matches!.every((m) => m.status === 'completed')
  const sb = STATUS_BADGE[currentTournament.status]

  async function handleShareTournament() {
    const ok = await shareTournamentInvite({
      title: currentTournament.title,
      entryCode: currentTournament.entry_code,
      date: formatDate(currentTournament.date),
      startTime: currentTournament.start_time,
    })
    haptic(ok ? 'success' : 'error')
    if (!ok) {
      alert('Не удалось открыть шаринг. Скопируйте код турнира: ' + currentTournament.entry_code)
    }
  }

  async function handleReplaceParticipant(userId: number, firstName: string) {
    const raw = window.prompt(`Кем заменить ${firstName}? Введи @username или user id`)
    if (!raw) return
    const value = raw.trim()
    if (!value) return

    const payload = /^\d+$/.test(value)
      ? { new_user_id: Number(value) }
      : { new_username: value.replace(/^@/, '') }

    await replaceParticipant({ userId, payload })
  }

  function handleLeaveTournament() {
    if (!window.confirm('Точно выйти из турнира?')) return
    leave()
  }

  async function handleCopyCode() {
    try {
      await navigator.clipboard.writeText(currentTournament.entry_code)
      haptic('success')
    } catch {
      haptic('error')
      alert(`Код турнира: ${currentTournament.entry_code}`)
    }
  }

  return (
    <div className="flex flex-col">
      <PageHeader title="" backTo="/tournaments" />

      {/* Hero */}
      <div className="px-4 pb-4">
        <div className="flex items-start justify-between gap-2 mb-1">
          <h1 className="text-tg-text font-extrabold text-xl flex-1">{currentTournament.title}</h1>
          <Badge variant={sb.variant}>{sb.label}</Badge>
        </div>
        <p className="text-tg-muted text-sm mb-1">
          {FORMAT_LABELS[currentTournament.format]} · {formatDate(currentTournament.date)} · {currentTournament.start_time.slice(0, 5)}
        </p>
        {currentTournament.venue_name && (
          <p className="text-tg-muted text-xs mb-3 inline-flex items-center gap-1.5">
            <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
            {currentTournament.venue_name}
          </p>
        )}
        {currentTournament.description && (
          <p className="text-tg-text text-sm leading-relaxed mb-3">{currentTournament.description}</p>
        )}

        {/* Stats row */}
        <div className="mb-4 rounded-tg p-px bg-[linear-gradient(135deg,rgba(255,255,255,0.16),rgba(255,255,255,0.03))]">
          <div className="bg-tg-card rounded-[15px] p-4 flex items-center">
            <div className="flex-1 text-center">
              <p className="text-white font-extrabold text-[24px] leading-none">
                {currentTournament.participant_count}/{currentTournament.max_participants}
              </p>
              <p className="text-tg-text text-[10px] font-semibold mt-1">Участников</p>
            </div>
            <div className="w-px h-8 bg-white/15" />
            <div className="flex-1 text-center">
              <p className="text-white font-extrabold text-[24px] leading-none">{currentTournament.courts_count}</p>
              <p className="text-tg-text text-[10px] font-semibold mt-1">Кортов</p>
            </div>
            <div className="w-px h-8 bg-white/15" />
            <div className="flex-1 text-center">
              <button
                onClick={handleCopyCode}
                className="w-full py-1.5 active:opacity-80 flex flex-col items-center"
              >
                <p className="text-white font-extrabold text-[22px] leading-none">
                  {currentTournament.entry_code}
                </p>
                <p className="text-tg-text text-[10px] font-semibold mt-1 inline-flex items-center gap-1">
                  Код
                  <Copy className="h-3 w-3" strokeWidth={2.2} />
                </p>
              </button>
            </div>
          </div>
        </div>

        {/* Action buttons */}
        <div className="flex flex-col gap-2">
          {currentTournament.status !== 'cancelled' && (
            <button
              onClick={handleShareTournament}
              className={cn(
                'w-full font-bold text-sm py-2.5 rounded-3xl active:opacity-70 inline-flex items-center justify-center gap-2',
                currentTournament.status === 'active'
                  ? 'bg-tg-accent text-tg-btn-text'
                  : 'bg-white/10 text-tg-text',
              )}
            >
              <Link2 className="h-4 w-4" strokeWidth={2} />
              Поделиться турниром
            </button>
          )}
          {isOrganizer && currentTournament.status === 'draft' && (
            <button
              onClick={() => openReg()}
              disabled={isOpening}
              className="w-full bg-tg-accent text-tg-btn-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
            >
              {isOpening ? '...' : (
                <span className="inline-flex items-center gap-2">
                  <Play className="h-4 w-4" strokeWidth={2} />
                  Открыть регистрацию
                </span>
              )}
            </button>
          )}
          {isOrganizer && currentTournament.status === 'registration' && (
            <button
              onClick={() => start()}
              disabled={isStarting || currentTournament.participant_count < 4}
              className="w-full bg-tg-accent2 text-white font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
            >
              {isStarting ? '...' : (
                <span className="inline-flex items-center gap-2">
                  <Rocket className="h-4 w-4" strokeWidth={2} />
                  {`Запустить турнир (${currentTournament.participant_count} уч.)`}
                </span>
              )}
            </button>
          )}
          {isOrganizer && ['draft', 'registration', 'active'].includes(currentTournament.status) && (
            <button
              onClick={() => cancelTournament()}
              disabled={isCancelling}
              className="w-full bg-red-500/20 text-red-300 font-bold text-sm py-2.5 rounded-3xl border border-red-500/30 active:opacity-70 disabled:opacity-60"
            >
              {isCancelling ? '...' : (
                <span className="inline-flex items-center gap-2">
                  <Ban className="h-4 w-4" strokeWidth={2} />
                  Отменить турнир
                </span>
              )}
            </button>
          )}
          {isOrganizer && currentTournament.status === 'active' && allMatchesCompleted && (
            <button
              onClick={() => completeTournament()}
              disabled={isCompleting}
              className="w-full bg-tg-accent text-tg-btn-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
            >
              {isCompleting ? '...' : (
                <span className="inline-flex items-center gap-2">
                  <Flag className="h-4 w-4" strokeWidth={2} />
                  Завершить турнир
                </span>
              )}
            </button>
          )}
          {currentTournament.status === 'registration' && !isParticipant && !isFull && (
            <button
              onClick={() => join()}
              disabled={isJoining}
              className="w-full bg-tg-accent text-tg-btn-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
            >
              {isJoining ? '...' : (
                <span className="inline-flex items-center gap-2">
                  <UserPlus className="h-4 w-4" strokeWidth={2} />
                  Присоединиться
                </span>
              )}
            </button>
          )}
          {isParticipant && currentTournament.status === 'registration' && (
            <button
              onClick={handleLeaveTournament}
              disabled={isLeaving}
              className="w-full bg-white/10 text-tg-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
            >
              {isLeaving ? '...' : (
                <span className="inline-flex items-center gap-2">
                  <LogOut className="h-4 w-4" strokeWidth={2} />
                  Выйти из турнира
                </span>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-tg-border px-4 mb-4">
        {(['info', 'matches', 'leaderboard'] as Tab[]).map(t => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={cn(
              'flex-1 py-2.5 text-xs font-bold transition-colors',
              tab === t ? 'text-tg-accent border-b-2 border-tg-accent' : 'text-tg-muted',
            )}
          >
            {t === 'info' ? (
              <span className="inline-flex items-center gap-1.5">
                <Users className="h-4 w-4" strokeWidth={2} />
                Участники
              </span>
            ) : t === 'matches' ? (
              <span className="inline-flex items-center gap-1.5">
                <Volleyball className="h-4 w-4" strokeWidth={2} />
                Матчи
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5">
                <ListChecks className="h-4 w-4" strokeWidth={2} />
                Таблица
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab content */}
      <div className="px-4 pb-6">
        {tab === 'info' && (
          <div className="flex flex-col gap-2">
            {currentTournament.participants && currentTournament.participants.length > 0 ? (
              currentTournament.participants.map(p => (
                <div key={p.id} className="flex items-center gap-3 bg-tg-card rounded-tg-sm px-3 py-2.5">
                  <Avatar
                    firstName={p.user.first_name}
                    lastName={p.user.last_name}
                    photoUrl={p.user.photo_url}
                    size="md"
                  />
                  <div className="flex-1 min-w-0">
                    <p className="text-tg-text text-sm font-bold">
                      {p.user.first_name} {p.user.last_name ?? ''}
                      {p.partner && <span className="text-tg-muted font-normal"> / {p.partner.first_name}</span>}
                    </p>
                    {p.user.username && <p className="text-tg-muted text-xs">@{p.user.username}</p>}
                  </div>
                  <span className="text-[10px] font-bold px-2 py-1 rounded-full bg-tg-secondary text-tg-accent border border-tg-border">
                    {p.user.level}
                  </span>
                  <span className="text-tg-muted text-xs">★ {p.user.rating.toFixed(1)}</span>
                  {canModerateParticipants && p.user.id !== currentTournament.organizer.id && (
                    <button
                      onClick={() => void handleReplaceParticipant(p.user.id, p.user.first_name)}
                      disabled={isReplacingParticipant}
                      className="text-[10px] font-bold px-2 py-1 rounded-full bg-white/10 text-tg-text disabled:opacity-50"
                    >
                      Заменить
                    </button>
                  )}
                </div>
              ))
            ) : (
              <p className="text-tg-muted text-sm text-center py-4">Нет участников</p>
            )}
          </div>
        )}

        {tab === 'matches' && (
          <div className="flex flex-col gap-2">
            {currentTournament.matches && currentTournament.matches.length > 0 ? (
              currentTournament.matches.map(m => (
                <MatchCard
                  key={m.id}
                  match={m}
                  tournamentId={currentTournament.id}
                  canManageResults={isOrganizer || isAdmin}
                />
              ))
            ) : (
              <p className="text-tg-muted text-sm text-center py-4">
                {currentTournament.status === 'active' ? 'Загрузка матчей...' : 'Матчи появятся после старта'}
              </p>
            )}
          </div>
        )}

        {tab === 'leaderboard' && (
          <div>
            {currentTournament.leaderboard && currentTournament.leaderboard.length > 0 ? (
              <div className="flex flex-col gap-0 rounded-tg overflow-hidden">
                {/* Header */}
                <div className="bg-tg-card/50 flex px-3 py-2 text-tg-muted text-[10px] font-semibold uppercase tracking-wide">
                  <span className="w-6">#</span>
                  <span className="flex-1">Пара</span>
                  <span className="w-8 text-center">В</span>
                  <span className="w-8 text-center">П</span>
                  <span className="w-10 text-center">Очки</span>
                </div>
                {currentTournament.leaderboard.map(entry => (
                  <div
                    key={entry.user.id}
                    className={cn(
                      'flex items-center px-3 py-3 border-b border-tg-border last:border-0',
                      entry.rank === 1 ? 'bg-tg-accent/10' : 'bg-tg-card',
                    )}
                  >
                    <span className={cn('w-6 font-extrabold text-sm inline-flex items-center justify-center', entry.rank <= 3 ? 'text-tg-accent' : 'text-tg-muted')}>
                      {entry.rank <= 3 ? <Medal className="h-4 w-4" strokeWidth={2} /> : entry.rank}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className="text-tg-text text-sm font-bold truncate">
                        {entry.user.first_name}
                        {entry.partner && ` / ${entry.partner.first_name}`}
                      </p>
                      <p className="text-tg-muted text-[10px]">Сеты: +{entry.sets_won}/-{entry.sets_lost}</p>
                    </div>
                    <span className="w-8 text-center text-tg-accent text-sm font-bold">{entry.wins}</span>
                    <span className="w-8 text-center text-red-400 text-sm">{entry.losses}</span>
                    <span className="w-10 text-center text-tg-text font-extrabold text-sm">{entry.points}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-tg-muted text-sm text-center py-4">
                Таблица обновится после первых результатов
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
