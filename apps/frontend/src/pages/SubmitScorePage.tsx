import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Trophy } from 'lucide-react'
import { tournamentsApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'
import { POINT_FORMATS, parseSets } from '@/lib/score'

type SetRow = { a: string; b: string }

const EMPTY_SETS: SetRow[] = [{ a: '', b: '' }, { a: '', b: '' }, { a: '', b: '' }]

function onlyDigits(value: string, maxLen: number): string {
  return value.replace(/\D/g, '').slice(0, maxLen)
}

export function SubmitScorePage() {
  const { tournamentId, matchId } = useParams<{ tournamentId: string; matchId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [rows, setRows] = useState<SetRow[]>(EMPTY_SETS)
  const [pickedWinner, setPickedWinner] = useState<1 | 2 | null>(null)
  const [hydrated, setHydrated] = useState(false)

  const { data: tournament } = useQuery({
    queryKey: ['tournament', tournamentId],
    queryFn: () => tournamentsApi.get(Number(tournamentId)),
    enabled: !!tournamentId,
  })

  const match = tournament?.matches?.find((m) => m.id === Number(matchId))
  const isPoints = tournament ? POINT_FORMATS.has(tournament.format) : false
  // A result that is already recorded is being corrected, not entered.
  const isCorrection = match?.status === 'completed'

  useEffect(() => {
    if (hydrated || !match) return
    if (match.status === 'completed') {
      const sets = parseSets(match.score_team1)
      if (sets.length > 0) {
        const filled = sets.slice(0, 3).map(([a, b]) => ({ a: String(a), b: String(b) }))
        setRows([...filled, ...EMPTY_SETS].slice(0, 3))
      }
    }
    setHydrated(true)
  }, [match, hydrated])

  const filledRows = useMemo(
    () => (isPoints ? rows.slice(0, 1) : rows).filter((r) => r.a !== '' && r.b !== ''),
    [rows, isPoints],
  )
  const halfFilled = (isPoints ? rows.slice(0, 1) : rows).some((r) => (r.a === '') !== (r.b === ''))

  // The winner follows from the score whenever the score decides it.
  const winnerByScore: 1 | 2 | null = useMemo(() => {
    if (filledRows.length === 0) return null
    const total1 = filledRows.reduce((s, r) => s + Number(r.a), 0)
    const total2 = filledRows.reduce((s, r) => s + Number(r.b), 0)
    const sets1 = filledRows.filter((r) => Number(r.a) > Number(r.b)).length
    const sets2 = filledRows.filter((r) => Number(r.b) > Number(r.a)).length
    const [lead1, lead2] = isPoints || sets1 === sets2 ? [total1, total2] : [sets1, sets2]
    if (lead1 === lead2) return null
    return lead1 > lead2 ? 1 : 2
  }, [filledRows, isPoints])
  const winnerTeam = winnerByScore ?? pickedWinner
  const isDraw = filledRows.length > 0 && winnerByScore === null

  const scoreTeam1 = filledRows.map((r) => `${Number(r.a)}-${Number(r.b)}`).join(', ')
  const scoreTeam2 = filledRows.map((r) => `${Number(r.b)}-${Number(r.a)}`).join(', ')

  const { mutate: submit, isPending, error } = useMutation({
    mutationFn: () => {
      const payload = { score_team1: scoreTeam1, score_team2: scoreTeam2, winner_team: winnerTeam! }
      return isCorrection
        ? tournamentsApi.correctScore(Number(tournamentId), Number(matchId), payload)
        : tournamentsApi.submitScore(Number(tournamentId), Number(matchId), payload)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', tournamentId] })
      queryClient.invalidateQueries({ queryKey: ['rating'] })
      navigate(`/tournaments/${tournamentId}`)
    },
  })
  const errorDetail = error
    ? ((error as { response?: { status?: number; data?: { detail?: unknown } } }).response)
    : null
  const errorMsg = error
    ? errorDetail?.status === 403
      ? 'Вносить результат может только организатор или админ.'
      : typeof errorDetail?.data?.detail === 'string'
        ? errorDetail.data.detail
        : 'Не удалось сохранить результат. Попробуйте ещё раз.'
    : null

  const canSubmit = filledRows.length > 0 && !halfFilled && winnerTeam !== null

  function teamLabel(
    p1: { first_name: string } | null,
    p2: { first_name: string } | null,
  ) {
    return `${p1?.first_name ?? '?'} / ${p2?.first_name ?? '?'}`
  }

  const team1Label = match ? teamLabel(match.team1_player1, match.team1_player2) : 'Команда 1'
  const team2Label = match ? teamLabel(match.team2_player1, match.team2_player2) : 'Команда 2'

  function setCell(index: number, side: 'a' | 'b', value: string) {
    setRows((prev) =>
      prev.map((r, i) => (i === index ? { ...r, [side]: onlyDigits(value, isPoints ? 3 : 2) } : r)),
    )
  }

  const inputCls =
    'w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-lg font-bold text-center outline-none focus:border-tg-accent/50 transition-colors'

  return (
    <div className="flex flex-col">
      <PageHeader
        title={isCorrection ? 'Исправить результат' : 'Результат матча'}
        backTo={`/tournaments/${tournamentId}`}
      />

      <div className="px-4 flex flex-col gap-4 pb-6">
        <div>
          <p className="ui-label mb-2">
            {isPoints ? 'Сколько очков набрала каждая пара' : 'Счёт по сетам'}
          </p>
          <div className="flex gap-3 items-end mb-1">
            <p className="flex-1 text-tg-muted text-[11px] truncate text-center">{team1Label}</p>
            <span className="w-4" />
            <p className="flex-1 text-tg-muted text-[11px] truncate text-center">{team2Label}</p>
          </div>
          <div className="flex flex-col gap-2">
            {(isPoints ? rows.slice(0, 1) : rows).map((row, i) => (
              <div key={i} className="flex gap-3 items-center">
                <input
                  type="text"
                  inputMode="numeric"
                  aria-label={`${team1Label}${isPoints ? '' : `, сет ${i + 1}`}`}
                  value={row.a}
                  onChange={(e) => setCell(i, 'a', e.target.value)}
                  placeholder={isPoints ? '21' : i === 2 ? '—' : '6'}
                  className={inputCls}
                />
                <span className="w-4 text-center text-tg-muted font-bold">:</span>
                <input
                  type="text"
                  inputMode="numeric"
                  aria-label={`${team2Label}${isPoints ? '' : `, сет ${i + 1}`}`}
                  value={row.b}
                  onChange={(e) => setCell(i, 'b', e.target.value)}
                  placeholder={isPoints ? '15' : i === 2 ? '—' : '4'}
                  className={inputCls}
                />
              </div>
            ))}
          </div>
          {!isPoints && (
            <p className="text-tg-muted text-xs mt-2">
              Третий сет заполняйте, только если он был.
            </p>
          )}
        </div>

        <div>
          <p className="ui-label mb-2">
            {isDraw ? 'Счёт равный — выберите победителя' : 'Победитель'}
          </p>
          <div className="flex gap-3">
            {([1, 2] as const).map((team) => (
              <button
                key={team}
                type="button"
                disabled={!isDraw}
                onClick={() => setPickedWinner(team)}
                className={cn(
                  'flex-1 py-3 rounded-tg-sm border font-bold text-sm transition-colors',
                  winnerTeam === team
                    ? 'border-tg-accent bg-tg-accent/10 text-tg-accent'
                    : 'border-tg-border bg-tg-card text-tg-muted',
                )}
              >
                <span className="inline-flex items-center gap-1.5">
                  <Trophy className="h-4 w-4" strokeWidth={2} />
                  {team === 1 ? team1Label : team2Label}
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="bg-tg-card rounded-tg-sm p-3">
          <p className="ui-text-secondary text-center">
            {isCorrection
              ? 'Таблица и рейтинг игроков будут пересчитаны по новому результату.'
              : 'Результат сразу попадает в таблицу турнира и в рейтинг игроков.'}
          </p>
        </div>

        {errorMsg && <p className="text-red-400 text-sm text-center">{errorMsg}</p>}

        <button
          type="button"
          onClick={() => submit()}
          disabled={!canSubmit || isPending}
          className={cn(
            'w-full font-extrabold text-[15px] py-3.5 rounded-3xl flex items-center justify-center gap-2',
            canSubmit ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
          )}
        >
          {isPending && <Spinner className="w-5 h-5" />}
          {isCorrection ? 'Сохранить исправление' : 'Сохранить результат'}
        </button>
      </div>
    </div>
  )
}
