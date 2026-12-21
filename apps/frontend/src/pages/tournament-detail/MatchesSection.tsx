/**
 * Matches list (matches tab) — all rounds with headers, my-match highlight,
 * walkover badge, and per-match walkover button for organizer.
 *
 * Refactored from R1-only display in 2026-05.
 */
import { ChevronDown, ChevronUp, UserX } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Tournament, TournamentMatch } from '@/lib/api'
import { cn, formatTime } from '@/lib/utils'
import { BracketView } from './BracketView'
import { LadderView } from './LadderView'
import { isBloom } from '@/lib/theme'

interface Props {
  tournament: Tournament
  /** Current viewer's User.id (NOT telegram_id). Used to highlight their match. */
  myUserId: number | undefined
  /** Whether the viewer can declare walkovers (organizer or admin). */
  canModerate: boolean
  /** Called when organizer clicks walkover for a side. */
  onWalkover?: (matchId: number, winnerTeam: 1 | 2) => void
  /**
   * Bloom: the organizer's «кто вносит счёт» setting. true = match players
   * enter results, false = organizer only. undefined = default behaviour.
   */
  participantsEnterScores?: boolean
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
function roundLabel(roundNo: number, totalRounds: number): string {
  if (roundNo === totalRounds) return 'Финал'
  if (roundNo === totalRounds - 1) return 'Полуфинал'
  if (roundNo === totalRounds - 2) return 'Четвертьфинал'
  return `Раунд ${roundNo}`
}

export function MatchesSection({
  tournament,
  myUserId,
  canModerate,
  onWalkover,
  participantsEnterScores,
}: Props) {
  const navigate = useNavigate()
  const matches = tournament.matches ?? []
  // Score entry is allowed for participants of a scheduled match, and for
  // any moderator (organizer/admin) at any time before completion.
  const canEnterScore = (m: TournamentMatch): boolean => {
    if (m.status === 'completed') return false
    if (canModerate) return true
    if (participantsEnterScores === false) return false
    return isMyMatch(m, myUserId)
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

  const allRounds = useMemo(() => [...byRound.keys()].sort((a, b) => a - b), [byRound])
  const totalRounds = allRounds.length
  // Bloom: show only rounds already played plus the current one (the first
  // round that still has unfinished matches); future rounds stay hidden.
  const rounds = useMemo(() => {
    if (!isBloom) return allRounds
    const current = allRounds.find((r) => (byRound.get(r) ?? []).some((x) => x.status !== 'completed'))
    return current === undefined ? allRounds : allRounds.filter((r) => r <= current)
  }, [allRounds, byRound])
  const [pickedRound, setPickedRound] = useState<number | null>(null)
  const bloomRound = pickedRound !== null && rounds.includes(pickedRound) ? pickedRound : rounds[rounds.length - 1]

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
      {isBloom && rounds.length > 1 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {rounds.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setPickedRound(r)}
              className={cn(
                'px-4 py-1.5 rounded-full border text-sm font-semibold whitespace-nowrap',
                r === bloomRound
                  ? 'bg-tg-accent text-tg-btn-text border-tg-accent'
                  : 'border-tg-border text-tg-text',
              )}
            >
              Раунд {r}
            </button>
          ))}
        </div>
      )}

      {!isBloom && tournament.format !== 'social_games' && (
        <p className="text-tg-muted text-sm">
          Победители проходят дальше. Тапните на раунд, чтобы свернуть/раскрыть.
        </p>
      )}

      {isBloom && participantsEnterScores !== undefined && (() => {
        const mine = (byRound.get(bloomRound) ?? []).find((m) => isMyMatch(m, myUserId) && canEnterScore(m))
        return (
          <div className="order-last flex flex-col items-center gap-1.5 mt-1">
            {mine && !canModerate && (
              <button
                type="button"
                onClick={() => goToScore(mine.id)}
                className="w-full h-12 rounded-full border border-[#D2BCBC] text-tg-text font-semibold active:opacity-70"
              >
                Ввести счёт моего матча
              </button>
            )}
            <p className="text-[12px] text-tg-muted text-center">
              {participantsEnterScores
                ? 'Организатор разрешил участникам вносить счёт'
                : 'Счёт матчей вносит организатор'}
            </p>
          </div>
        )
      })()}

      {(isBloom ? [bloomRound] : rounds).map((roundNo) => {
        const roundMatches = byRound.get(roundNo) ?? []
        const isOpen = isBloom || expanded.has(roundNo)
        const completed = roundMatches.filter((m) => m.status === 'completed').length
        const label = isBloom ? `Раунд ${roundNo} из ${totalRounds}` : roundLabel(roundNo, totalRounds)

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
