/**
 * Matches list (matches tab) — round 1 schedule with my-match highlight.
 * Extracted from TournamentDetailPage in 2026-05.
 */
import type { Tournament, TournamentMatch } from '@/lib/api'
import { cn, formatTime } from '@/lib/utils'

interface Props {
  tournament: Tournament
  /** Current viewer's User.id (NOT telegram_id). Used to highlight their match. */
  myUserId: number | undefined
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

export function MatchesSection({ tournament, myUserId }: Props) {
  const matches = (tournament.matches ?? []).filter((m) => m.round === 1)

  return (
    <div className="flex flex-col gap-4">
      <p className="text-tg-muted text-sm">
        Распределение на первую игру. Дальше пары формируются самостоятельно.
      </p>
      {matches.length === 0 ? (
        <p className="text-tg-muted text-sm text-center py-4">Нет матчей</p>
      ) : (
        matches
          .sort((a, b) => a.match_number - b.match_number)
          .map((m) => {
            const isMine = isMyMatch(m, myUserId)
            return (
              <div
                key={m.id}
                className={cn(
                  'rounded-tg border p-4',
                  isMine
                    ? 'border-[var(--brand-accent-primary,#14B875)] border-2'
                    : 'border-tg-border bg-transparent',
                )}
              >
                <div className="flex items-center justify-between mb-3">
                  <span className="text-tg-muted text-xs font-semibold">
                    Корт {m.court_number ?? m.match_number}
                  </span>
                  {m.scheduled_time && (
                    <span className="text-tg-muted text-xs">
                      {formatTime(m.scheduled_time)}
                    </span>
                  )}
                </div>
                <div className="flex items-stretch justify-between gap-4 min-h-[2rem]">
                  <div className="flex flex-col justify-center gap-2 flex-1 min-w-0">
                    <p className="text-tg-text text-sm">
                      <span className="font-medium">{playerLabel(m.team1_player1)}</span>
                      <span className="text-tg-muted text-xs ml-1.5">
                        {m.team1_player1?.level ?? '—'}
                      </span>
                    </p>
                    <p className="text-tg-text text-sm">
                      <span className="font-medium">{playerLabel(m.team1_player2)}</span>
                      <span className="text-tg-muted text-xs ml-1.5">
                        {m.team1_player2?.level ?? '—'}
                      </span>
                    </p>
                  </div>
                  <div className="flex flex-col justify-center items-center shrink-0 px-2">
                    <span className="text-tg-muted text-xs font-semibold">vs</span>
                    {m.status === 'completed'
                      && m.score_team1 != null
                      && m.score_team2 != null && (
                        <span className="font-mono text-tg-accent text-xs mt-1">
                          {m.score_team1} : {m.score_team2}
                        </span>
                      )}
                  </div>
                  <div className="flex flex-col justify-center gap-2 flex-1 min-w-0 text-right">
                    <p className="text-tg-text text-sm">
                      <span className="font-medium">{playerLabel(m.team2_player1)}</span>
                      <span className="text-tg-muted text-xs ml-1.5">
                        {m.team2_player1?.level ?? '—'}
                      </span>
                    </p>
                    <p className="text-tg-text text-sm">
                      <span className="font-medium">{playerLabel(m.team2_player2)}</span>
                      <span className="text-tg-muted text-xs ml-1.5">
                        {m.team2_player2?.level ?? '—'}
                      </span>
                    </p>
                  </div>
                </div>
              </div>
            )
          })
      )}
    </div>
  )
}
