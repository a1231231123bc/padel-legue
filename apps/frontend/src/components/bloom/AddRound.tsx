import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { createPortal } from 'react-dom'

import { BloomButton } from '@/components/bloom/BloomActionBar'
import { tr } from '@/i18n'
import { tournamentsApi, type Tournament, type TournamentMatch } from '@/lib/api'

const GRACE_MS = 2 * 3600_000

/** The server closes a started game 2h after this moment, so later a round can't be added. */
function isOver(t: Tournament): boolean {
  return Date.now() >= new Date(`${t.date}T${t.start_time.slice(0, 5)}:00Z`).getTime() + GRACE_MS
}

function pair(a: TournamentMatch['team1_player1'], b: TournamentMatch['team1_player1']): string {
  return [a, b].map((u) => u?.first_name ?? '—').join(' + ')
}

/** Who meets whom, whatever the court or the side: equal keys mean the same round. */
function matchupKey(matches: TournamentMatch[]): string {
  return matches
    .map((m) =>
      [[m.team1_player1?.id, m.team1_player2?.id], [m.team2_player1?.id, m.team2_player2?.id]]
        .map((ids) => ids.sort().join('+'))
        .sort()
        .join(':'),
    )
    .sort()
    .join('|')
}

/**
 * Bloom, fixed pairs: the organizer adds one more round by picking an earlier
 * one to replay. `tournament` holds one level group's matches in a split game.
 */
export function AddRound({ tournament, groupNo }: { tournament: Tournament; groupNo?: number }) {
  const [open, setOpen] = useState(false)
  const queryClient = useQueryClient()
  const matches = tournament.matches ?? []
  const lastRound = Math.max(0, ...matches.map((m) => m.round))

  const { mutate: add, isPending, error, reset } = useMutation({
    mutationFn: (round: number) =>
      tournamentsApi.repeatRound(tournament.id, { round, last_round: lastRound, group_no: groupNo }),
    onSuccess: () => {
      setOpen(false)
      queryClient.invalidateQueries({ queryKey: ['tournament', String(tournament.id)] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })

  if (tournament.format !== 'round_robin' || lastRound === 0 || isOver(tournament)) return null

  // Distinct rounds, the one to play next first: played least often, then longest ago.
  const byKey = new Map<string, { round: TournamentMatch[]; times: number; last: number }>()
  for (let r = 1; r <= lastRound; r++) {
    const round = matches.filter((m) => m.round === r).sort((x, y) => x.match_number - y.match_number)
    if (!round.length) continue
    const key = matchupKey(round)
    const seen = byKey.get(key)
    byKey.set(key, { round: seen?.round ?? round, times: (seen?.times ?? 0) + 1, last: r })
  }
  const options = [...byKey.values()].sort((x, y) => x.times - y.times || x.last - y.last)
  const detail = (error as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail
  const close = () => !isPending && setOpen(false)

  return (
    <>
      <BloomButton
        tone="secondary"
        size="md"
        className="mt-4"
        onClick={() => {
          reset()
          setOpen(true)
        }}
      >
        <Plus className="h-4 w-4" strokeWidth={2} />
        {tr('Добавить раунд')}
      </BloomButton>
      {open && createPortal(
        <div className="fixed inset-0 z-[220] flex items-end sm:items-center justify-center p-4">
          <button aria-label={tr('Закрыть')} className="absolute inset-0 bg-black/60" onClick={close} />
          <div
            role="dialog"
            aria-modal="true"
            className="relative w-full max-w-md max-h-[85vh] overflow-y-auto bg-tg-card border border-tg-border rounded-tg p-4"
          >
            <p className="text-tg-text text-base font-bold">{tr('Раунд {n}: кто с кем играет?', { n: lastRound + 1 })}</p>
            {tournament.status === 'completed' && (
              <p className="text-tg-muted text-[13px] mt-1">{tr('Игра снова станет идущей, таблица продолжится.')}</p>
            )}
            <div className="flex flex-col gap-2.5 mt-4">
              {options.map(({ round }, i) => (
                <button
                  key={round[0].round}
                  type="button"
                  disabled={isPending}
                  onClick={() => add(round[0].round)}
                  className="w-full rounded-[14px] border border-tg-border px-3 py-3 text-left active:opacity-70 disabled:opacity-50"
                >
                  <span className="block text-[12px] text-tg-muted mb-1">
                    {tr('Как в раунде {n}', { n: round[0].round })}
                    {i === 0 && options.length > 1 ? ` · ${tr('следующий по кругу')}` : ''}
                  </span>
                  {round.map((m) => (
                    <span key={m.id} className="block text-[14px] text-tg-text leading-snug mt-1">
                      {pair(m.team1_player1, m.team1_player2)}
                      <span className="text-tg-muted"> — </span>
                      {pair(m.team2_player1, m.team2_player2)}
                    </span>
                  ))}
                </button>
              ))}
            </div>
            {error && (
              <p role="alert" className="text-red-400 text-sm mt-3">
                {typeof detail === 'string' ? detail : tr('Не получилось добавить раунд. Попробуйте ещё раз.')}
              </p>
            )}
            <BloomButton tone="secondary" size="md" className="mt-4" onClick={close} disabled={isPending}>
              {tr('Отмена')}
            </BloomButton>
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}
