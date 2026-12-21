/**
 * Matches list (matches tab) — all rounds with headers, my-match highlight,
 * walkover badge, and per-match walkover button for organizer.
 *
 * Refactored from R1-only display in 2026-05.
 */
import { ChevronDown, ChevronUp, UserX } from 'lucide-react'
import { matchScore } from '@/lib/score'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Tournament, TournamentMatch } from '@/lib/api'
import { cn, formatTime } from '@/lib/utils'
import { BracketView } from './BracketView'
import { LadderView } from './LadderView'

interface Props {
  tournament: Tournament
  /** Current viewer's User.id (NOT telegram_id). Used to highlight their match. */
  myUserId: number | undefined
  /** Whether the viewer can declare walkovers (organizer or admin). */
  canModerate: boolean
  /** Called when organizer clicks walkover for a side. */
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

/** Round label: R1 → "Раунд 1", semifinal/final based on remaining matches. */
function roundLabel(roundNo: number, _totalRounds: number): string {
  // This list is used for table formats (Americano, Mexicano, round robin…):
  // the last round is just another round, not a final.
  return `Раунд ${roundNo}`
}

export function MatchesSection({
  tournament,
  myUserId,
  canModerate,
  onWalkover,
}: Props) {
  const navigate = useNavigate()
  const matches = tournament.matches ?? []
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

  // Group by round
  const byRound = useMemo(() => {
    const m = new Map<number, TournamentMatch[]>()
    for (const x of matches) {
      const arr = m.get(x.round) ?? []
      arr.push(x)
      m.set(x.round, arr)
    }
    for (const arr of m.values()) {
      arr.sort((a, b) => a.match_number - b.match_number)
    }
    return m
  }, [matches])

  const rounds = useMemo(() => [...byRound.keys()].sort((a, b) => a - b), [byRound])
  const totalRounds = rounds.length

  // Default: latest round expanded; earlier rounds collapsed (shows progression)
  const [expanded, setExpanded] = useState<Set<number>>(() => {
    if (rounds.length === 0) return new Set()
    const lastWithMatches = rounds[rounds.length - 1]
    return new Set([lastWithMatches])
  })
  const toggle = (r: number) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(r)) next.delete(r)
      else next.add(r)
      return next
    })

  if (rounds.length === 0) {
    return <p className="text-tg-muted text-sm text-center py-4">Нет матчей</p>
  }

  // Bracket-style formats get the visual bracket; league/social formats keep
  // the accordion-by-rounds list which fits a flat round-robin schedule better.
  if (tournament.format === 'single_elimination') {
    return (
      <BracketView
        tournament={tournament}
        myUserId={myUserId}
        canModerate={canModerate}
        onWalkover={onWalkover}
      />
    )
  }

  // Court-ladder formats — show top→bottom court stack with a round selector.
  if (tournament.format === 'king_of_court' || tournament.format === 'escalera') {
    return (
      <LadderView
        tournament={tournament}
        myUserId={myUserId}
        canModerate={canModerate}
        onWalkover={onWalkover}
      />
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-tg-muted text-sm">
        Тапните на раунд, чтобы свернуть или раскрыть.
        {canModerate && ' Тап по матчу — внести или исправить счёт.'}
      </p>

      {rounds.map((roundNo) => {
        const roundMatches = byRound.get(roundNo) ?? []
        const isOpen = expanded.has(roundNo)
        const completed = roundMatches.filter((m) => m.status === 'completed').length
        const label = roundLabel(roundNo, totalRounds)

        return (
          <div key={roundNo} className="rounded-tg border border-tg-border overflow-hidden">
            <button
              type="button"
              onClick={() => toggle(roundNo)}
              className="w-full flex items-center justify-between gap-3 px-4 py-3 active:opacity-70 bg-tg-card"
            >
              <span className="font-semibold text-tg-text">{label}</span>
              <span className="text-xs text-tg-muted">
                {completed}/{roundMatches.length}
              </span>
              {isOpen ? (
                <ChevronUp className="h-4 w-4 text-tg-muted" strokeWidth={2} />
              ) : (
                <ChevronDown className="h-4 w-4 text-tg-muted" strokeWidth={2} />
              )}
            </button>

            {isOpen && (
              <div className="flex flex-col gap-3 p-3">
                {roundMatches.map((m) => {
                  const isMine = isMyMatch(m, myUserId)
                  const t1Won = m.winner_team === 1
                  const t2Won = m.winner_team === 2
                  const clickable = canEnterScore(m)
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
                          : 'border-tg-border bg-transparent',
                        clickable && 'active:opacity-70 cursor-pointer',
                      )}
                    >
                      <div className="flex items-center justify-between mb-2">
                        <span className="text-tg-muted text-xs font-semibold">
                          Корт {m.court_number ?? m.match_number}
                          {m.is_walkover && (
                            <span className="ml-2 text-amber-400">walkover</span>
                          )}
                        </span>
                        {m.scheduled_time && (
                          <span className="text-tg-muted text-xs">
                            {formatTime(m.scheduled_time)}
                          </span>
                        )}
                      </div>
                      <div className="flex items-stretch justify-between gap-3 min-h-[2rem]">
                        <div
                          className={cn(
                            'flex flex-col justify-center gap-1 flex-1 min-w-0',
                            t1Won && 'font-semibold',
                          )}
                        >
                          <p className="text-tg-text text-sm truncate">
                            {playerLabel(m.team1_player1)}
                            <span className="text-tg-muted text-xs ml-1">
                              {m.team1_player1?.level ?? '—'}
                            </span>
                          </p>
                          <p className="text-tg-text text-sm truncate">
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
                                {matchScore(m.score_team1, m.score_team2)}
                              </span>
                            )}
                          {m.is_walkover && (
                            <span className="text-amber-400 text-[10px] mt-1">W/O</span>
                          )}
                        </div>
                        <div
                          className={cn(
                            'flex flex-col justify-center gap-1 flex-1 min-w-0 text-right',
                            t2Won && 'font-semibold',
                          )}
                        >
                          <p className="text-tg-text text-sm truncate">
                            {playerLabel(m.team2_player1)}
                            <span className="text-tg-muted text-xs ml-1">
                              {m.team2_player1?.level ?? '—'}
                            </span>
                          </p>
                          <p className="text-tg-text text-sm truncate">
                            {playerLabel(m.team2_player2)}
                            <span className="text-tg-muted text-xs ml-1">
                              {m.team2_player2?.level ?? '—'}
                            </span>
                          </p>
                        </div>
                      </div>

                      {/* Walkover buttons — visible to organizer/admin on scheduled matches with both sides set */}
                      {canModerate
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
                              Команда 2 не пришла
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
                              Команда 1 не пришла
                            </button>
                          </div>
                        )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
