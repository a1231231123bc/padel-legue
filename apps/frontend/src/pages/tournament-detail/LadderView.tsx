/**
 * Court-ladder visualisation for King of Court & Escalera.
 *
 * Both formats use a ranked stack of courts (Court 1 = top/throne,
 * Court N = bottom/basement). Pairs move up on win and down on loss
 * round-to-round. This view renders the selected round as a vertical
 * ladder so it's obvious who's playing on which court right now.
 */
import { ChevronDown, ChevronUp, UserX } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Tournament, TournamentMatch } from '@/lib/api'
import { cn, formatTime } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { tr } from '@/i18n'

interface Props {
  tournament: Tournament
  myUserId: number | undefined
  canModerate: boolean
  /** Whether the viewer can fix a result that is already in. */
  canCorrectScores?: boolean
  onWalkover?: (matchId: number, winnerTeam: 1 | 2) => void
}

function playerLabel(u: { first_name: string; last_name?: string | null } | null): string {
  return u ? `${u.first_name} ${u.last_name ?? ''}`.trim() || '—' : '—'
}

function isMyMatch(m: TournamentMatch, myId: number | undefined): boolean {
  if (myId == null) return false
  return [
    m.team1_player1?.id,
    m.team1_player2?.id,
    m.team2_player1?.id,
    m.team2_player2?.id,
  ].includes(myId)
}

function courtRank(courtNo: number, courts: number[]): string {
  if (courts.length > 1 && courtNo === courts[0]) return tr('👑 Корт {n} (Трон)', { n: courtNo })
  if (courts.length > 1 && courtNo === courts[courts.length - 1]) return tr('Корт {n} (Подвал)', { n: courtNo })
  return `${tr('Корт')} ${courtNo}`
}

export function LadderView({
  tournament,
  myUserId,
  canModerate,
  canCorrectScores,
  onWalkover,
}: Props) {
  const navigate = useNavigate()
  const matches = tournament.matches ?? []
  // A level group plays on its own courts, e.g. 3 and 4; otherwise the ladder is 1..N.
  const booked = tournament.level_groups?.length && tournament.court_numbers
    ? tournament.court_numbers
    : Array.from({ length: Math.max(1, tournament.courts_count) }, (_, i) => i + 1)
  // Fewer players than places: the spare courts at the bottom stay empty.
  const courts = booked.filter((c) => matches.some((m) => (m.court_number ?? m.match_number) === c))

  const byRound = useMemo(() => {
    const m = new Map<number, TournamentMatch[]>()
    for (const x of matches) {
      const arr = m.get(x.round) ?? []
      arr.push(x)
      m.set(x.round, arr)
    }
    for (const arr of m.values()) {
      arr.sort((a, b) => (a.court_number ?? 0) - (b.court_number ?? 0))
    }
    return m
  }, [matches])

  const rounds = useMemo(() => [...byRound.keys()].sort((a, b) => a - b), [byRound])

  // Default-select the latest round with matches (the current round).
  const [selectedRound, setSelectedRound] = useState<number | null>(
    () => (rounds.length > 0 ? rounds[rounds.length - 1] : null),
  )

  // Track which earlier-round cards are expanded (latest auto-open).
  const [expandedHistory, setExpandedHistory] = useState<Set<number>>(new Set())
  const toggleHistory = (r: number) =>
    setExpandedHistory((prev) => {
      const next = new Set(prev)
      if (next.has(r)) next.delete(r)
      else next.add(r)
      return next
    })

  if (rounds.length === 0) {
    return <p className="text-tg-muted text-sm text-center py-4">{tr('Нет матчей')}</p>
  }

  const activeRound = selectedRound ?? rounds[rounds.length - 1]
  const activeMatches = byRound.get(activeRound) ?? []

  const canEnterScore = (m: TournamentMatch): boolean => {
    if (m.status === 'completed') return !!canCorrectScores
    if (canModerate) return true
    return isMyMatch(m, myUserId)
  }
  const goToScore = (matchId: number) => {
    navigate(`/tournaments/${tournament.id}/matches/${matchId}/score`)
  }

  const isKoC = tournament.format === 'king_of_court'

  return (
    <div className="flex flex-col gap-3">
      <p className="text-tg-muted text-xs">
        {isKoC
          ? tr('Победитель — на корт выше, проигравший — на корт ниже. На верхнем корте и в подвале остаются.')
          : tr('Команды поднимаются и опускаются по корту после каждого раунда. Пары не меняются.')}
      </p>

      {/* Round selector */}
      <div className="flex gap-2 overflow-x-auto pb-1">
        {rounds.map((r) => {
          const isActive = r === activeRound
          const completed = (byRound.get(r) ?? []).filter((m) => m.status === 'completed').length
          const total = (byRound.get(r) ?? []).length
          return (
            <button
              type="button"
              key={r}
              onClick={() => setSelectedRound(r)}
              className={cn(
                'shrink-0 px-3 py-1.5 rounded-tg-sm text-sm border whitespace-nowrap',
                isActive
                  ? 'bg-tg-accent text-white border-tg-accent font-semibold'
                  : 'border-tg-border text-tg-text bg-transparent',
              )}
            >
              R{r}
              <span className={cn('ml-1.5 text-xs', isActive ? 'text-white/80' : 'text-tg-muted')}>
                {completed}/{total}
              </span>
            </button>
          )
        })}
      </div>

      {/* Ladder for the selected round */}
      <div className="flex flex-col gap-2">
        {activeMatches.map((m) => {
          const isMine = isMyMatch(m, myUserId)
          const t1Won = m.winner_team === 1
          const t2Won = m.winner_team === 2
          const clickable = canEnterScore(m)
          const courtNo = m.court_number ?? m.match_number

          return (
            <div
              key={m.id}
              role={clickable ? 'button' : undefined}
              tabIndex={clickable ? 0 : undefined}
              onClick={clickable ? () => goToScore(m.id) : undefined}
              onKeyDown={
                clickable
                  ? (e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        goToScore(m.id)
                      }
                    }
                  : undefined
              }
              className={cn(
                'rounded-tg border p-3',
                isMine
                  ? 'border-[var(--brand-accent-primary,#14B875)] border-2'
                  : 'border-tg-border bg-tg-card',
                clickable && 'active:opacity-70 cursor-pointer',
              )}
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-tg-text text-sm font-semibold">
                  {courtRank(courtNo, courts)}
                </span>
                <div className="flex items-center gap-2">
                  {m.is_walkover && (
                    <span className="text-amber-400 text-[10px] font-semibold">W/O</span>
                  )}
                  {m.scheduled_time && (
                    <span className="text-tg-muted text-xs">
                      {formatTime(m.scheduled_time)}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-stretch justify-between gap-3 min-h-[2rem]">
                <div
                  className={cn(
                    'flex flex-col justify-center gap-1 flex-1 min-w-0',
                    t1Won && 'font-semibold',
                  )}
                >
                  <p className="text-tg-text text-sm truncate player-name">
                    {playerLabel(m.team1_player1)}
                    <span className="text-tg-muted text-xs ml-1">
                      {m.team1_player1?.level ?? '—'}
                    </span>
                  </p>
                  <p className="text-tg-text text-sm truncate player-name">
                    {playerLabel(m.team1_player2)}
                    <span className="text-tg-muted text-xs ml-1">
                      {m.team1_player2?.level ?? '—'}
                    </span>
                  </p>
                </div>
                <div className="flex flex-col justify-center items-center shrink-0 px-2">
                  <span className="text-tg-muted text-xs font-semibold">vs</span>
                  {m.status === 'completed'
                    && !m.is_walkover
                    && m.score_team1 != null
                    && m.score_team2 != null && (
                      <span className="font-mono text-tg-accent text-xs mt-1 whitespace-nowrap">
                        {m.score_team1} : {m.score_team2}
                      </span>
                    )}
                </div>
                <div
                  className={cn(
                    'flex flex-col justify-center gap-1 flex-1 min-w-0 text-right',
                    t2Won && 'font-semibold',
                  )}
                >
                  <p className="text-tg-text text-sm truncate player-name">
                    {playerLabel(m.team2_player1)}
                    <span className="text-tg-muted text-xs ml-1">
                      {m.team2_player1?.level ?? '—'}
                    </span>
                  </p>
                  <p className="text-tg-text text-sm truncate player-name">
                    {playerLabel(m.team2_player2)}
                    <span className="text-tg-muted text-xs ml-1">
                      {m.team2_player2?.level ?? '—'}
                    </span>
                  </p>
                </div>
              </div>

              {!isBloom
                && canModerate
                && m.status === 'scheduled'
                && (m.team1_player1 || m.team1_player2)
                && (m.team2_player1 || m.team2_player2) && (
                  <div className="mt-3 pt-2 border-t border-tg-border flex gap-2">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onWalkover?.(m.id, 1)
                      }}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 text-xs text-amber-400 active:opacity-70 py-2 border border-amber-400/30 rounded-tg-sm"
                    >
                      <UserX className="h-3.5 w-3.5" strokeWidth={2} />
                      {tr('Команда 2 не пришла')}
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        onWalkover?.(m.id, 2)
                      }}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 text-xs text-amber-400 active:opacity-70 py-2 border border-amber-400/30 rounded-tg-sm"
                    >
                      <UserX className="h-3.5 w-3.5" strokeWidth={2} />
                      {tr('Команда 1 не пришла')}
                    </button>
                  </div>
                )}
            </div>
          )
        })}
      </div>

      {canCorrectScores && activeMatches.some((m) => m.status === 'completed') && (
        <p className="text-xs text-tg-muted text-center">{tr('Чтобы исправить счёт, нажмите на матч')}</p>
      )}

      {/* Previous-round history collapsibles (older rounds when not selected) */}
      {rounds.filter((r) => r !== activeRound).length > 0 && (
        <div className="mt-2 flex flex-col gap-2">
          <p className="text-tg-muted text-xs">{tr('История раундов')}</p>
          {rounds
            .filter((r) => r !== activeRound)
            .map((r) => {
              const isOpen = expandedHistory.has(r)
              const rm = byRound.get(r) ?? []
              const completed = rm.filter((m) => m.status === 'completed').length
              return (
                <div key={r} className="rounded-tg border border-tg-border overflow-hidden">
                  <button
                    type="button"
                    onClick={() => toggleHistory(r)}
                    className="w-full flex items-center justify-between gap-3 px-3 py-2 active:opacity-70 bg-tg-card"
                  >
                    <span className="text-tg-text text-sm">{tr('Раунд')} {r}</span>
                    <span className="text-xs text-tg-muted">{completed}/{rm.length}</span>
                    {isOpen ? (
                      <ChevronUp className="h-4 w-4 text-tg-muted" strokeWidth={2} />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-tg-muted" strokeWidth={2} />
                    )}
                  </button>
                  {isOpen && (
                    <div className="flex flex-col gap-2 p-3">
                      {rm.map((m) => (
                        <div key={m.id} className="text-xs text-tg-muted">
                          <span className="text-tg-text">{courtRank(m.court_number ?? 0, courts)}:</span>{' '}
                          {playerLabel(m.team1_player1)} + {playerLabel(m.team1_player2)}{' '}
                          <span className="font-mono">
                            {m.score_team1 ?? '?'}:{m.score_team2 ?? '?'}
                          </span>{' '}
                          {playerLabel(m.team2_player1)} + {playerLabel(m.team2_player2)}
                          {m.is_walkover && <span className="text-amber-400 ml-1">W/O</span>}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )
            })}
        </div>
      )}
    </div>
  )
}
