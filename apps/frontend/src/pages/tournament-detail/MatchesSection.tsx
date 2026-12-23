/**
 * Matches list (matches tab) — all rounds with headers, my-match highlight,
 * walkover badge, and per-match walkover button for organizer.
 *
 * Refactored from R1-only display in 2026-05.
 */
import { ChevronDown, ChevronUp, Pencil, UserX } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Tournament, TournamentMatch } from '@/lib/api'
import { cn, formatTime } from '@/lib/utils'
import { BracketView } from './BracketView'
import { LadderView } from './LadderView'
import { isBloom } from '@/lib/theme'
import { BloomButton } from '@/components/bloom/BloomActionBar'
import { tr } from '@/i18n'

interface Props {
  tournament: Tournament
  /** Current viewer's User.id (NOT telegram_id). Used to highlight their match. */
  myUserId: number | undefined
  /** Whether the viewer can declare walkovers (organizer or admin). */
  canModerate: boolean
  /** Whether the viewer can fix a result that is already in. */
  canCorrectScores?: boolean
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
  if (roundNo === totalRounds) return tr('Финал')
  if (roundNo === totalRounds - 1) return tr('Полуфинал')
  if (roundNo === totalRounds - 2) return tr('Четвертьфинал')
  return `${tr('Раунд')} ${roundNo}`
}

export function MatchesSection({
  tournament,
  myUserId,
  canModerate,
  canCorrectScores,
  onWalkover,
  participantsEnterScores,
}: Props) {
  const navigate = useNavigate()
  const matches = tournament.matches ?? []
  // Score entry is allowed for participants of a scheduled match, and for
  // any moderator (organizer/admin) at any time before completion.
  const canEnterScore = (m: TournamentMatch): boolean => {
    // Other formats draw the next round from the results (same rule on the server).
    if (m.status === 'completed') return !!canCorrectScores && ['round_robin', 'americano'].includes(tournament.format)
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
    return <p className="text-tg-muted text-sm text-center py-4">{tr('Нет матчей')}</p>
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
      {isBloom && (
        <p className="text-[13px] text-tg-muted">{tr('Раунд {a} из {b}', { a: bloomRound, b: totalRounds })}</p>
      )}
      {isBloom && rounds.length > 1 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {rounds.map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setPickedRound(r)}
              className={cn(
                'h-9 px-4 rounded-full border-[1.5px] text-sm font-semibold whitespace-nowrap',
                r === bloomRound
                  ? 'bg-[#8F2752] text-[#FFF3EE] border-[#C4587F]'
                  : 'border-[#6E3A4C] text-tg-text',
              )}
            >
              {tr('Раунд')} {r}
            </button>
          ))}
        </div>
      )}

      {!isBloom && tournament.format !== 'social_games' && (
        <p className="text-tg-muted text-sm">
          {tr('Победители проходят дальше. Тапните на раунд, чтобы свернуть/раскрыть.')}
        </p>
      )}

      {isBloom && participantsEnterScores !== undefined && (() => {
        const mine = (byRound.get(bloomRound) ?? []).find((m) => isMyMatch(m, myUserId) && canEnterScore(m))
        return (
          <div className="order-last flex flex-col items-center gap-1.5 mt-1">
            {mine && !canModerate && (
              <BloomButton tone="secondary" size="md" onClick={() => goToScore(mine.id)}>
                <Pencil className="h-4 w-4" strokeWidth={2} />
                {tr('Ввести счёт моего матча')}
              </BloomButton>
            )}
            {(byRound.get(bloomRound) ?? []).some((m) => m.status === 'completed' && canEnterScore(m)) && (
              <p className="text-[12px] text-tg-muted text-center">{tr('Чтобы исправить счёт, нажмите на матч')}</p>
            )}
            <p className="text-[12px] text-tg-muted text-center">
              {participantsEnterScores
                ? tr('Организатор разрешил участникам вносить счёт')
                : tr('Счёт матчей вносит организатор')}
            </p>
          </div>
        )
      })()}

      {isBloom && (
        <div className="flex flex-col gap-6 mt-3">
          {(byRound.get(bloomRound) ?? []).map((m) => {
            const isMine = isMyMatch(m, myUserId)
            const clickable = canEnterScore(m)
            const hasScore = m.status === 'completed' && !m.is_walkover && m.score_team1 != null && m.score_team2 != null
            const team = (a: typeof m.team1_player1, b: typeof m.team1_player1, won: boolean) => (
              <div className={cn('flex-1 flex flex-col items-center justify-center gap-0.5 text-center text-[15px] leading-tight min-w-0', won ? 'font-bold' : 'font-semibold')}>
                <span className="player-name">{playerLabel(a)}</span>
                <span className="player-name">{playerLabel(b)}</span>
              </div>
            )
            return (
              <div
                key={m.id}
                role={clickable ? 'button' : undefined}
                tabIndex={clickable ? 0 : undefined}
                onClick={clickable ? () => goToScore(m.id) : undefined}
                className={cn(
                  'relative rounded-[14px] border bg-[#4C2131] px-2 pt-5 pb-3',
                  isMine ? 'border-[#D2BCBC]' : 'border-[#6E3A4C]',
                  clickable && 'active:opacity-70 cursor-pointer',
                )}
              >
                <div className="absolute -top-[15px] left-1/2 -translate-x-1/2">
                  <span className="bloom-pill">
                    {tr('Корт')} {m.court_number ?? m.match_number}{isMine ? tr(' · вы') : ''}
                  </span>
                </div>
                <div className="flex items-stretch">
                  {team(m.team1_player1, m.team1_player2, m.winner_team === 1)}
                  {hasScore ? (
                    <div className="flex items-center px-1.5">
                      <span className="px-2 py-0.5 rounded-full bg-[#8F2752] border border-[#C4587F] text-[#FFF3EE] text-[13px] font-bold whitespace-nowrap tabular-nums">
                        {m.score_team1} : {m.score_team2}
                      </span>
                    </div>
                  ) : m.is_walkover ? (
                    <div className="flex items-center px-1.5 text-[12px] text-[#EBC2A6]">W/O</div>
                  ) : (
                    <div className="w-px bg-[#6E3A4C] mx-2" />
                  )}
                  {team(m.team2_player1, m.team2_player2, m.winner_team === 2)}
                </div>
                {canModerate
                  && m.status === 'scheduled'
                  && (m.team1_player1 || m.team1_player2)
                  && (m.team2_player1 || m.team2_player2) && (
                    <div className="mt-3 pt-2.5 border-t border-[#6E3A4C] flex gap-2 px-1">
                      {([1, 2] as const).map((w) => (
                        <button
                          key={w}
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation()
                            onWalkover?.(m.id, w)
                          }}
                          className="flex-1 inline-flex items-center justify-center gap-1.5 h-9 rounded-full border border-[#6E3A4C] text-[12px] text-tg-muted active:opacity-70"
                        >
                          <UserX className="h-3.5 w-3.5" strokeWidth={2} />
                          {w === 1 ? tr('Команда 2 не пришла') : tr('Команда 1 не пришла')}
                        </button>
                      ))}
                    </div>
                  )}
              </div>
            )
          })}
        </div>
      )}

      {(isBloom ? [] : rounds).map((roundNo) => {
        const roundMatches = byRound.get(roundNo) ?? []
        const isOpen = isBloom || expanded.has(roundNo)
        const completed = roundMatches.filter((m) => m.status === 'completed').length
        const label = isBloom ? tr('Раунд {a} из {b}', { a: roundNo, b: totalRounds }) : roundLabel(roundNo, totalRounds)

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
                          {tr('Корт')} {m.court_number ?? m.match_number}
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
            )}
          </div>
        )
      })}
    </div>
  )
}
