/**
 * Visual bracket for Single Elimination tournaments.
 *
 * Renders rounds as columns: R1 ─ R2 ─ … ─ Final, each later column with
 * fewer (and proportionally larger-spaced) match cards. Connecting elbow
 * lines tie pairs of matches in column N to their winner slot in column
 * N+1. Horizontally-scrollable on narrow Telegram WebView.
 */
import { useNavigate } from 'react-router-dom'
import { sideScore } from '@/lib/score'
import { Trophy, UserX } from 'lucide-react'
import type { Tournament, TournamentMatch } from '@/lib/api'
import { cn, formatTime } from '@/lib/utils'

interface Props {
  tournament: Tournament
  myUserId: number | undefined
  canModerate: boolean
  onWalkover?: (matchId: number, winnerTeam: 1 | 2) => void
}

function playerLabel(u: { first_name: string; last_name?: string | null } | null): string {
  return u ? `${u.first_name} ${u.last_name ?? ''}`.trim() || '—' : '—'
}

function isMyMatch(m: TournamentMatch, myId: number | undefined): boolean {
  if (myId == null) return false
  return [m.team1_player1?.id, m.team1_player2?.id, m.team2_player1?.id, m.team2_player2?.id].includes(myId)
}

function roundLabel(roundNo: number, totalRounds: number): string {
  if (roundNo === totalRounds) return 'Финал'
  if (roundNo === totalRounds - 1) return 'Полуфинал'
  if (roundNo === totalRounds - 2) return 'Четвертьфинал'
  return `Раунд ${roundNo}`
}

const MATCH_HEIGHT = 96 // px — keep in sync with .match-card height
const ROW_GAP = 16

export function BracketView({ tournament, myUserId, canModerate, onWalkover }: Props) {
  const navigate = useNavigate()
  const matches = tournament.matches ?? []

  // Group by round
  const byRound = new Map<number, TournamentMatch[]>()
  for (const m of matches) {
    if (!byRound.has(m.round)) byRound.set(m.round, [])
    byRound.get(m.round)!.push(m)
  }
  const rounds = [...byRound.keys()].sort((a, b) => a - b)
  const totalRounds = rounds.length
  if (totalRounds === 0) {
    return <p className="text-tg-muted text-sm text-center py-4">Сетка не сгенерирована</p>
  }

  const r1Matches = (byRound.get(rounds[0]) ?? []).length || 1

  // Results are entered — and, if a typo slipped in, corrected — by the
  // organiser or an admin only; the server refuses everybody else.
  const canEnterScore = (m: TournamentMatch): boolean => {
    if (!canModerate) return false
    if (tournament.status !== 'active' && tournament.status !== 'completed') return false
    if (!m.team1_player1 || !m.team1_player2 || !m.team2_player1 || !m.team2_player2) return false
    if (m.status === 'completed') return !m.is_walkover
    return tournament.status === 'active'
  }
  const goToScore = (matchId: number) => {
    navigate(`/tournaments/${tournament.id}/matches/${matchId}/score`)
  }

  // Champion (final winner)
  const champion = (() => {
    if (tournament.status !== 'completed') return null
    const finalRound = byRound.get(rounds[rounds.length - 1])
    if (!finalRound || finalRound.length !== 1) return null
    const f = finalRound[0]
    if (f.winner_team === 1) return [f.team1_player1, f.team1_player2]
    if (f.winner_team === 2) return [f.team2_player1, f.team2_player2]
    return null
  })()

  return (
    <div className="-mx-4">
      <div className="overflow-x-auto px-4 pb-2">
        <div
          className="flex gap-4 min-w-fit"
          style={{ minHeight: r1Matches * (MATCH_HEIGHT + ROW_GAP) }}
        >
          {rounds.map((roundNo, colIdx) => {
            const list = (byRound.get(roundNo) ?? []).sort((a, b) => a.match_number - b.match_number)
            const completed = list.filter((m) => m.status === 'completed').length
            return (
              <div
                key={roundNo}
                className="flex flex-col"
                style={{ minWidth: '220px' }}
              >
                <div className="flex items-baseline justify-between mb-2 px-1">
                  <span className="text-tg-text font-bold text-sm">
                    {roundLabel(roundNo, totalRounds)}
                  </span>
                  <span className="text-tg-muted text-xs">
                    {completed}/{list.length}
                  </span>
                </div>
                <div
                  className="flex flex-col justify-around flex-1"
                  style={{ paddingTop: colIdx === 0 ? 0 : MATCH_HEIGHT * (2 ** colIdx - 1) / 2 }}
                >
                  {list.map((m) => {
                    const isMine = isMyMatch(m, myUserId)
                    const t1Won = m.winner_team === 1
                    const t2Won = m.winner_team === 2
                    const clickable = canEnterScore(m)
                    return (
                      <div key={m.id} className="relative" style={{ marginBottom: ROW_GAP }}>
                        {/* connector to next round */}
                        {colIdx < rounds.length - 1 && (
                          <div
                            aria-hidden
                            className="absolute top-1/2 -right-4 w-4 border-t border-tg-border"
                          />
                        )}
                        <div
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
                            'rounded-tg p-2.5 bg-tg-card border transition-opacity',
                            isMine
                              ? 'border-2 border-[var(--brand-accent-primary,#14B875)]'
                              : 'border-tg-border',
                            clickable && 'cursor-pointer active:opacity-70',
                          )}
                          style={{ minHeight: MATCH_HEIGHT }}
                        >
                          <div className="flex items-center justify-between mb-1.5">
                            <span className="text-tg-muted text-[10px] font-semibold uppercase tracking-wide">
                              Корт {m.court_number ?? m.match_number}
                            </span>
                            <div className="flex items-center gap-1.5">
                              {m.is_walkover && (
                                <span className="text-amber-400 text-[10px] font-semibold">W/O</span>
                              )}
                              {m.scheduled_time && (
                                <span className="text-tg-muted text-[10px]">
                                  {formatTime(m.scheduled_time)}
                                </span>
                              )}
                            </div>
                          </div>

                          <TeamRow
                            p1={m.team1_player1}
                            p2={m.team1_player2}
                            score={sideScore(m.score_team1)}
                            won={t1Won}
                            walkover={!!m.is_walkover}
                          />
                          <div className="my-1 border-t border-dashed border-tg-border/50" />
                          <TeamRow
                            p1={m.team2_player1}
                            p2={m.team2_player2}
                            score={sideScore(m.score_team2)}
                            won={t2Won}
                            walkover={!!m.is_walkover}
                          />
                        </div>

                        {/* walkover micro buttons for organizer */}
                        {canModerate
                          && m.status === 'scheduled'
                          && (m.team1_player1 || m.team1_player2)
                          && (m.team2_player1 || m.team2_player2) && (
                            <div className="flex gap-1 mt-1">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation()
                                  onWalkover?.(m.id, 1)
                                }}
                                className="flex-1 inline-flex items-center justify-center gap-1 text-[10px] text-amber-400 active:opacity-70 py-1 border border-amber-400/30 rounded-md"
                                title="Команда 2 не пришла → проход T1"
                              >
                                <UserX className="h-3 w-3" strokeWidth={2} />
                                W/O T1
                              </button>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation()
                                  onWalkover?.(m.id, 2)
                                }}
                                className="flex-1 inline-flex items-center justify-center gap-1 text-[10px] text-amber-400 active:opacity-70 py-1 border border-amber-400/30 rounded-md"
                                title="Команда 1 не пришла → проход T2"
                              >
                                <UserX className="h-3 w-3" strokeWidth={2} />
                                W/O T2
                              </button>
                            </div>
                          )}
                      </div>
                    )
                  })}
                </div>
              </div>
            )
          })}

          {/* Trophy column (after the final) */}
          {champion && (
            <div className="flex flex-col items-center justify-center" style={{ minWidth: '180px' }}>
              <div className="flex flex-col items-center gap-2 p-3 rounded-tg border border-amber-400/40 bg-gradient-to-br from-amber-400/10 to-amber-500/5">
                <Trophy className="h-7 w-7 text-amber-400" strokeWidth={2.5} />
                <p className="text-amber-400 font-bold text-xs uppercase tracking-wide">Champion</p>
                {champion.filter(Boolean).map((u) => (
                  <p key={u!.id} className="text-tg-text text-sm font-semibold text-center">
                    {u!.first_name} {u!.last_name ?? ''}
                  </p>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

function TeamRow({
  p1, p2, score, won, walkover,
}: {
  p1: { id: number; first_name: string; last_name?: string | null; level: string } | null
  p2: { id: number; first_name: string; last_name?: string | null; level: string } | null
  score: string | null
  won: boolean
  walkover: boolean
}) {
  return (
    <div className={cn('flex items-center gap-2', won && 'font-semibold')}>
      <div className="flex-1 min-w-0">
        <p className="text-tg-text text-xs truncate">{playerLabel(p1)}</p>
        <p className="text-tg-text text-xs truncate">{playerLabel(p2)}</p>
      </div>
      <div className="shrink-0 text-right">
        {won && !walkover && (
          <span className="font-mono text-tg-accent text-xs">{score ?? ''}</span>
        )}
        {!won && score && !walkover && (
          <span className="font-mono text-tg-muted text-xs">{score}</span>
        )}
        {walkover && won && (
          <span className="text-amber-400 text-[10px] font-semibold">→</span>
        )}
      </div>
    </div>
  )
}
