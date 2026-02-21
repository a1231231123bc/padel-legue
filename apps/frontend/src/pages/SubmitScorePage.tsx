import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { tournamentsApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'

export function SubmitScorePage() {
  const { tournamentId, matchId } = useParams<{ tournamentId: string; matchId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [scoreTeam1, setScoreTeam1] = useState('')
  const [scoreTeam2, setScoreTeam2] = useState('')
  const [winnerTeam, setWinnerTeam] = useState<1 | 2 | null>(null)

  const { data: tournament } = useQuery({
    queryKey: ['tournament', tournamentId],
    queryFn: () => tournamentsApi.get(Number(tournamentId)),
    enabled: !!tournamentId,
  })

  const match = tournament?.matches?.find(m => m.id === Number(matchId))

  const { mutate: submit, isPending, isError } = useMutation({
    mutationFn: () =>
      tournamentsApi.submitScore(Number(tournamentId), Number(matchId), {
        score_team1: scoreTeam1,
        score_team2: scoreTeam2,
        winner_team: winnerTeam!,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', tournamentId] })
      navigate(`/tournaments/${tournamentId}?tab=matches`)
    },
  })

  const canSubmit = scoreTeam1.trim() && scoreTeam2.trim() && winnerTeam !== null

  function teamLabel(
    p1: { first_name: string } | null,
    p2: { first_name: string } | null,
  ) {
    return `${p1?.first_name ?? '?'} / ${p2?.first_name ?? '?'}`
  }

  const team1Label = match ? teamLabel(match.team1_player1, match.team1_player2) : 'Команда 1'
  const team2Label = match ? teamLabel(match.team2_player1, match.team2_player2) : 'Команда 2'

  return (
    <div className="flex flex-col">
      <PageHeader title="Результат матча" backTo={`/tournaments/${tournamentId}`} />

      <div className="px-4 flex flex-col gap-5 pb-8">
        {match?.status === 'pending_confirmation' && (
          <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-tg-sm p-3">
            <p className="text-yellow-400 text-sm font-semibold text-center">
              🕐 Результат уже внесён — ждём подтверждения второй команды
            </p>
            {match.score_team1 && (
              <p className="text-tg-muted text-xs text-center mt-1">
                {team1Label}: {match.score_team1} vs {team2Label}: {match.score_team2}
              </p>
            )}
          </div>
        )}

        {/* Winner selection */}
        <div>
          <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-2">Победитель *</p>
          <div className="flex gap-3">
            {([1, 2] as const).map(team => (
              <button
                key={team}
                onClick={() => setWinnerTeam(team)}
                className={cn(
                  'flex-1 py-3 rounded-tg-sm border font-bold text-sm transition-colors',
                  winnerTeam === team
                    ? 'border-tg-accent bg-tg-accent/10 text-tg-accent'
                    : 'border-tg-border bg-tg-card text-tg-muted',
                )}
              >
                🏆 {team === 1 ? team1Label : team2Label}
              </button>
            ))}
          </div>
        </div>

        {/* Score */}
        <div>
          <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-2">
            Счёт (например: 6-4, 7-5)
          </p>
          <div className="flex gap-3 items-center">
            <div className="flex-1">
              <p className="text-tg-muted text-[10px] mb-1 truncate">{team1Label}</p>
              <input
                type="text"
                value={scoreTeam1}
                onChange={e => setScoreTeam1(e.target.value)}
                placeholder="6-4, 7-5"
                className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm text-center outline-none focus:border-tg-accent/50 transition-colors"
              />
            </div>
            <span className="text-tg-muted font-bold mt-4">vs</span>
            <div className="flex-1">
              <p className="text-tg-muted text-[10px] mb-1 truncate">{team2Label}</p>
              <input
                type="text"
                value={scoreTeam2}
                onChange={e => setScoreTeam2(e.target.value)}
                placeholder="4-6, 5-7"
                className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm text-center outline-none focus:border-tg-accent/50 transition-colors"
              />
            </div>
          </div>
        </div>

        <div className="bg-tg-card rounded-tg-sm p-3">
          <p className="text-tg-muted text-xs text-center">
            Результат должны подтвердить оба участника матча. При несогласии — счёт сбросится.
          </p>
        </div>

        {isError && (
          <p className="text-red-400 text-sm text-center">Ошибка. Убедись, что ты участник этого матча.</p>
        )}

        <button
          onClick={() => submit()}
          disabled={!canSubmit || isPending}
          className={cn(
            'w-full font-extrabold text-[15px] py-3.5 rounded-3xl flex items-center justify-center gap-2',
            canSubmit ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
          )}
        >
          {isPending && <Spinner className="w-5 h-5" />}
          Отправить результат
        </button>
      </div>
    </div>
  )
}
