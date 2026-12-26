import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Info, Trophy } from 'lucide-react'
import { tournamentsApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { BloomCard } from '@/components/bloom/Ornaments'
import { BloomButton } from '@/components/bloom/BloomActionBar'
import { tr } from '@/i18n'
import { DRAW_FORMATS, LADDER_FORMATS } from './tournament-detail/utils'

export function SubmitScorePage() {
  const { tournamentId, matchId } = useParams<{ tournamentId: string; matchId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [scoreTeam1, setScoreTeam1] = useState('')
  const [scoreTeam2, setScoreTeam2] = useState('')
  const [winnerTeam, setWinnerTeam] = useState<1 | 2 | 'draw' | null>(null)
  const [redrawNext, setRedrawNext] = useState(false)

  const { data: tournament } = useQuery({
    queryKey: ['tournament', tournamentId],
    queryFn: () => tournamentsApi.get(Number(tournamentId)),
    enabled: !!tournamentId,
  })

  const match = tournament?.matches?.find(m => m.id === Number(matchId))

  const isCorrection = match?.status === 'completed'
  const matchKey = match?.id
  // Mexicano and the court ladders draw a round from the results before it. A
  // corrected result can redraw the newest round until a score is entered there.
  const format = tournament?.level_groups?.find((g) => g.no === match?.group_no)?.format ?? tournament?.format
  const canDraw = !!format && DRAW_FORMATS.includes(format)
  const laterRounds = isCorrection && format && LADDER_FORMATS.includes(format)
    ? (tournament?.matches ?? []).filter((m) => m.group_no === match.group_no && m.round > match.round)
    : []
  const newestRound = laterRounds.reduce((max, m) => Math.max(max, m.round), 0)
  const canRedraw = tournament?.status === 'active'
    && newestRound > 0
    // On a court ladder only the round right before decides who plays where.
    && (format === 'mexicano' || newestRound === (match?.round ?? 0) + 1)
    && laterRounds.every((m) => m.round !== newestRound || m.status === 'scheduled')
  const laterRoundsNote = laterRounds.length === 0 ? null : (
    <div className="flex flex-col gap-2">
      {!(canRedraw && redrawNext) && (
        <p className="text-[13px] text-tg-muted leading-snug">
          {tr('Уже составленные раунды останутся с прежними парами.')}
        </p>
      )}
      {canRedraw && (
        <label className="flex items-start gap-3 rounded-[14px] border border-tg-border bg-tg-card px-3.5 py-3 text-[14px] text-tg-text leading-snug">
          <input
            type="checkbox"
            checked={redrawNext}
            onChange={(e) => setRedrawNext(e.target.checked)}
            className="mt-0.5 h-5 w-5 shrink-0 accent-[var(--brand-accent-primary,#14B875)]"
          />
          {tr('Составить раунд {n} заново по новому счёту', { n: newestRound })}
        </label>
      )}
    </div>
  )
  useEffect(() => {
    if (!isCorrection || !match) return
    setScoreTeam1(match.score_team1 ?? '')
    setScoreTeam2(match.score_team2 ?? '')
    setWinnerTeam((match.winner_team as 1 | 2 | null) ?? (canDraw && match.score_team1 ? 'draw' : null))
    // Once per match: a background refresh must not overwrite what is being typed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [matchKey, isCorrection])

  const { mutate: submit, isPending, isError, error } = useMutation({
    mutationFn: () =>
      tournamentsApi.submitScore(Number(tournamentId), Number(matchId), {
        score_team1: scoreTeam1,
        score_team2: scoreTeam2,
        winner_team: winnerTeam === 'draw' ? null : winnerTeam,
        ...(canRedraw && redrawNext ? { redraw_next: true } : {}),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', tournamentId] })
      navigate(`/tournaments/${tournamentId}`)
    },
  })

  const detail = (error as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail
  const canSubmit = scoreTeam1.trim() && scoreTeam2.trim() && winnerTeam !== null

  function teamLabel(
    p1: { first_name: string; last_name?: string | null } | null,
    p2: { first_name: string; last_name?: string | null } | null,
  ) {
    if (isBloom) {
      // Full registered names, one player per line.
      const full = (p: typeof p1) => (p ? `${p.first_name} ${p.last_name ?? ''}`.trim() : '?')
      return `${full(p1)}\n${full(p2)}`
    }
    return `${p1?.first_name ?? '?'} / ${p2?.first_name ?? '?'}`
  }

  const team1Label = match ? teamLabel(match.team1_player1, match.team1_player2) : tr('Команда 1')
  const team2Label = match ? teamLabel(match.team2_player1, match.team2_player2) : tr('Команда 2')

  if (isBloom) {
    const lines = (label: string) => label.split('\n').map((l, i) => <span key={i} className="block">{l}</span>)
    const pill = match ? `${tr('Корт')} ${match.court_number ?? match.match_number} · ${tr('Раунд')} ${match.round}` : tr('Матч')
    return (
      <div className="flex flex-col min-h-full">
        <PageHeader title={tr('Результат матча')} backTo={`/tournaments/${tournamentId}`} />
        <div className="px-5 flex flex-col gap-4 pb-6 flex-1">
          <BloomCard label={pill} style={{ padding: '22px 10px 14px' }}>
            <div className="flex items-center">
              <div className="flex-1 text-center text-[15px] font-semibold leading-tight">{lines(team1Label)}</div>
              <span className="text-[12px] text-tg-muted px-2">vs</span>
              <div className="flex-1 text-center text-[15px] font-semibold leading-tight">{lines(team2Label)}</div>
            </div>
          </BloomCard>

          <div>
            <p className="ui-label mb-2.5">{tr('Победитель')}</p>
            <div className="flex gap-3">
              {([1, 2] as const).map((team) => {
                const on = winnerTeam === team
                return (
                  <button
                    key={team}
                    type="button"
                    onClick={() => setWinnerTeam(team)}
                    aria-pressed={on}
                    className={cn(
                      'relative flex-1 rounded-[14px] border px-2 pt-6 pb-4 flex flex-col items-center gap-2 text-[14px] font-semibold leading-tight active:opacity-80',
                      on ? 'bg-[#5E2A3C] border-[#C4587F] text-tg-text' : 'bg-[#4C2131] border-[#6E3A4C] text-tg-text',
                    )}
                  >
                    {on && (
                      <span className="absolute top-2 right-2 w-5 h-5 rounded-full bg-[#8F2752] border border-[#C4587F] flex items-center justify-center">
                        <Check className="h-3 w-3 text-[#FFF3EE]" strokeWidth={3} />
                      </span>
                    )}
                    <Trophy className="h-[18px] w-[18px] text-[#F5689B]" strokeWidth={1.8} />
                    <span className="text-center">{lines(team === 1 ? team1Label : team2Label)}</span>
                  </button>
                )
              })}
            </div>
            {canDraw && (
              <button
                type="button"
                onClick={() => setWinnerTeam('draw')}
                aria-pressed={winnerTeam === 'draw'}
                className={cn(
                  'relative mt-3 w-full h-[48px] rounded-[14px] border text-[14px] font-semibold text-tg-text active:opacity-80',
                  winnerTeam === 'draw' ? 'bg-[#5E2A3C] border-[#C4587F]' : 'bg-[#4C2131] border-[#6E3A4C]',
                )}
              >
                {winnerTeam === 'draw' && (
                  <span className="absolute top-1/2 -translate-y-1/2 right-3 w-5 h-5 rounded-full bg-[#8F2752] border border-[#C4587F] flex items-center justify-center">
                    <Check className="h-3 w-3 text-[#FFF3EE]" strokeWidth={3} />
                  </span>
                )}
                {tr('Ничья')}
              </button>
            )}
          </div>

          <div>
            <p className="ui-label mb-2.5">{tr('Счёт: геймы каждой пары')}</p>
            <div className="flex gap-2 items-end">
              {([[team1Label, scoreTeam1, setScoreTeam1, '6'], [team2Label, scoreTeam2, setScoreTeam2, '4']] as const).map(([label, value, set, ph], i) => (
                <div key={i} className="contents">
                  {i === 1 && <span className="text-[12px] text-tg-muted pb-5">vs</span>}
                  <div className="flex-1">
                    <p className="text-tg-muted text-[12px] mb-1.5 text-center leading-tight">{lines(label)}</p>
                    <input
                      type="text"
                      inputMode="text"
                      value={value}
                      onChange={(e) => set(e.target.value)}
                      placeholder={ph}
                      className="w-full h-[52px] bg-[#4C2131] border border-[#6E3A4C] rounded-[14px] px-3 text-tg-text text-[20px] font-semibold text-center outline-none placeholder:text-[#BC9EA4]/60 focus:border-[#C4587F]"
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <p className="flex gap-2.5 text-[14px] text-tg-muted leading-snug">
            <Info className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.8} />
            {isCorrection
              ? tr('Новый счёт заменит прежний, таблица и рейтинг пересчитаются.')
              : tr('Результат сразу попадёт в таблицу турнира. Несколько сетов вводите через запятую: 6, 7 и 4, 5.')}
          </p>

          {laterRoundsNote}

          {isError && (
            <p className="text-[#F2A08F] text-sm text-center">{typeof detail === 'string' ? detail : tr('Не удалось сохранить. Попробуйте ещё раз.')}</p>
          )}

          <BloomButton onClick={() => submit()} disabled={!canSubmit || isPending} className="mt-auto">
            {isPending && <Spinner className="w-5 h-5" />}
            {tr('Отправить результат')}
          </BloomButton>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col">
      <PageHeader title={tr('Результат матча')} backTo={`/tournaments/${tournamentId}`} />

      <div className="px-4 flex flex-col gap-4 pb-6">
        {/* Winner selection */}
        <div>
          <p className="ui-label mb-2">{tr('Победитель *')}</p>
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
                <span className="inline-flex items-center gap-1.5 player-name">
                  <Trophy className="h-4 w-4" strokeWidth={2} />
                  {team === 1 ? team1Label : team2Label}
                </span>
              </button>
            ))}
          </div>
          {canDraw && (
            <button
              onClick={() => setWinnerTeam('draw')}
              className={cn(
                'mt-3 w-full py-3 rounded-tg-sm border font-bold text-sm transition-colors',
                winnerTeam === 'draw'
                  ? 'border-tg-accent bg-tg-accent/10 text-tg-accent'
                  : 'border-tg-border bg-tg-card text-tg-muted',
              )}
            >
              {tr('Ничья')}
            </button>
          )}
        </div>

        {/* Score */}
        <div>
          <p className="ui-label mb-2">
            {tr('Счёт (например: 6-4, 7-5)')}
          </p>
          <div className="flex gap-3 items-center">
            <div className="flex-1">
              <p className="text-tg-muted text-[10px] mb-1 truncate player-name">{team1Label}</p>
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
              <p className="text-tg-muted text-[10px] mb-1 truncate player-name">{team2Label}</p>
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
          <p className="ui-text-secondary text-center">
            {tr('Результат фиксируется организатором турнира сразу после отправки.')}
          </p>
        </div>

        {isError && (
          <p className="text-red-400 text-sm text-center">{tr('Ошибка. Вносить результат может только организатор или админ.')}</p>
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
          {tr('Отправить результат')}
        </button>
      </div>
    </div>
  )
}
