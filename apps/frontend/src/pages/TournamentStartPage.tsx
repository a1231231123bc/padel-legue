/**
 * Bloom: organizer's «Запуск турнира» screen. Shows who signed up (by
 * gender for mixed pairs), lets the organizer change the format, switch
 * mixed pairs and «кто вносит счёт», then starts the tournament.
 */
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronLeft, Info } from 'lucide-react'
import { tournamentsApi, usersApi, type Tournament, type TournamentFormat, type TournamentSetup } from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'
import { BloomCard } from '@/components/bloom/Ornaments'
import { mixedCounts } from '@/components/bloom/MixedRegistration'
import {
  MixedPairsOption,
  ScoreEntryOption,
  readBloomOptions,
  settingsForFormat,
  type ScoreEntry,
} from '@/components/bloom/TournamentOptions'
import { LevelGroupsEditor, PairsEditor } from '@/components/bloom/LevelGroups'
import { groupProblem, hasUnplaced, placedPlayers, setupOf } from '@/lib/levelGroups'
import { PageHeader } from '@/components/ui/PageHeader'
import { BloomButton } from '@/components/bloom/BloomActionBar'
import { Spinner } from '@/components/ui/Spinner'
import { tr, getLang } from '@/i18n'

const FORMATS: Array<[TournamentFormat, string]> = [
  ['americano', 'Американо'],
  ['mexicano', 'Мексикано'],
  ['king_of_court', 'Король корта'],
  ['round_robin', 'Круговой'],
]

function errorText(e: unknown): string {
  const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  return tr('Не получилось. Попробуйте ещё раз')
}

function women(n: number): string {
  const m10 = n % 10
  const m = n % 100
  if (getLang() === 'en') return `${n} ${n === 1 ? 'woman' : 'women'}`
  if (m10 === 1 && m !== 11) return `${n} девушки`
  return `${n} девушек`
}
function men(n: number): string {
  const m10 = n % 10
  const m = n % 100
  if (getLang() === 'en') return `${n} ${n === 1 ? 'man' : 'men'}`
  if (m10 === 1 && m !== 11) return `${n} парня`
  return `${n} парней`
}

export function TournamentStartPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [error, setError] = useState<string | null>(null)

  const { data: t, isLoading } = useQuery({
    queryKey: ['tournament', id],
    queryFn: () => tournamentsApi.get(Number(id)),
  })
  const { data: me } = useQuery({ queryKey: ['me'], queryFn: usersApi.me, staleTime: 5 * 60_000 })

  const save = useMutation({
    mutationFn: (patch: { format?: TournamentFormat; mixed?: boolean; scoreEntry?: ScoreEntry }) => {
      const cur = t as Tournament
      const opts = readBloomOptions(cur.format_settings)
      return tournamentsApi.update(cur.id, {
        title: cur.title,
        description: cur.description ?? undefined,
        format: patch.format ?? cur.format,
        date: cur.date,
        start_time: cur.start_time.slice(0, 5),
        venue_name: cur.venue_name,
        courts_count: cur.courts_count,
        min_level: cur.min_level,
        max_level: cur.max_level,
        format_settings: {
          ...(patch.format ? settingsForFormat(patch.format, cur.format_settings) : cur.format_settings),
          mixed_pairs: patch.mixed ?? opts.mixedPairs,
          score_entry: patch.scoreEntry ?? opts.scoreEntry,
        },
      })
    },
    onMutate: () => setError(null),
    onSuccess: (updated) => {
      queryClient.setQueryData(['tournament', id], (old: Tournament | undefined) => ({ ...(old ?? {}), ...updated }))
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
    },
    onError: (e) => setError(errorText(e)),
  })

  const setup = useMutation({
    mutationFn: (next: TournamentSetup) => tournamentsApi.setup(Number(id), next),
    onMutate: () => setError(null),
    onSuccess: (updated) => {
      queryClient.setQueryData(['tournament', id], (old: Tournament | undefined) => ({ ...(old ?? {}), ...updated }))
    },
    onError: (e) => {
      setError(errorText(e))
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
    },
  })

  const start = useMutation({
    mutationFn: async () => {
      // Players who signed up after the split are shown in a group by level: save that.
      if (t && hasUnplaced(t)) await tournamentsApi.setup(Number(id), setupOf(t))
      return tournamentsApi.start(Number(id))
    },
    onMutate: () => setError(null),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      navigate(`/tournaments/${id}`, { replace: true })
    },
    onError: (e) => setError(errorText(e)),
  })

  if (isLoading || !t) {
    return (
      <div className="flex justify-center py-16">
        <Spinner />
      </div>
    )
  }

  const isModerator = me && me.role !== 'user' && (me.id === t.organizer.id || me.role === 'admin' || me.role === 'superadmin')
  const opts = readBloomOptions(t.format_settings)
  const confirmed = (t.participants ?? []).filter((p) => p.status === 'confirmed').length
  const c = opts.mixedPairs ? mixedCounts(t) : null
  const busy = save.isPending || setup.isPending || start.isPending
  const locked = busy || !isModerator
  const plan = setupOf(t)
  const split = plan.groups.length > 0
  const players = placedPlayers(t)
  const confirmedIds = new Set(players.filter((p) => p.status === 'confirmed').map((p) => p.user.id))
  const groupsReady = plan.groups.every(
    (g) => !groupProblem(g.format, g.court_numbers.length, g.user_ids.filter((x) => confirmedIds.has(x)).length),
  )

  let warning: string | null = null
  if (c) {
    const diff = c.men - c.women
    if (diff > 0) {
      warning = tr('Не хватает {who}. Смените формат или выключите микс-пары, тогда в турнир попадут парни из листа ожидания.', { who: women(diff) })
    } else if (diff < 0) {
      warning = tr('Не хватает {who}. Смените формат или выключите микс-пары, тогда в турнир попадут девушки из листа ожидания.', { who: men(-diff) })
    }
  }
  if (!warning && confirmed < 4) warning = tr('Для старта нужно минимум 4 участника.')

  // Split games are checked group by group, see ``groupsReady``.
  const oddPairs = !split && t.format === 'round_robin' && confirmed % 2 === 1
  if (!warning && oddPairs) warning = tr('Для фикс-пар нужно чётное число игроков, сейчас {n}', { n: confirmed })

  return (
    <div className="flex flex-col min-h-full px-4 pb-8">
      <PageHeader title="" backTo={`/tournaments/${id}`} className="px-0 pt-3 pb-0" />
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => navigate(`/tournaments/${id}`)}
          className="w-9 h-9 rounded-full border border-tg-border inline-flex items-center justify-center text-tg-text active:opacity-70"
          aria-label={tr('Назад')}
        >
          <ChevronLeft className="h-5 w-5" strokeWidth={1.8} />
        </button>
        <h1 className="bloom-title text-tg-text">{tr('Запуск турнира')}</h1>
      </div>
      <p className="mt-2 text-[13px] text-tg-muted">
        {t.title} — {formatDate(t.date)}, {t.start_time.slice(0, 5)}
      </p>

      <BloomCard label={tr('Перед стартом')} className="mt-6">
        <div className="flex flex-col gap-2.5">
          <div className="flex items-baseline justify-between">
            <span className="text-tg-text font-semibold text-[15px]">{tr('Записались')}</span>
            <span className="text-tg-text tabular-nums">
              <span className="text-[22px] font-medium">{confirmed}</span>
              <span className="text-[13px] text-tg-muted"> {tr('из')} {t.max_participants}</span>
            </span>
          </div>
          {c && (
            <>
              <div className="flex items-baseline justify-between text-[14px]">
                <span className="text-tg-muted">{tr('Девушки')}</span>
                <span className="text-tg-text font-semibold">
                  {tr('{a} из {b}', { a: c.women, b: c.half })}
                  {c.womenWaiting > 0 ? ` · ${c.womenWaiting} ${tr('в ожидании')}` : ''}
                </span>
              </div>
              <div className="flex items-baseline justify-between text-[14px]">
                <span className="text-tg-muted">{tr('Парни')}</span>
                <span className="text-tg-text font-semibold">
                  {tr('{a} из {b}', { a: c.men, b: c.half })}
                  {c.menWaiting > 0 ? ` · ${c.menWaiting} ${tr('в ожидании')}` : ''}
                </span>
              </div>
            </>
          )}
          {warning && (
            <div className="mt-1 pt-3 border-t border-tg-border flex gap-2 text-[12px] text-tg-muted leading-snug">
              <Info className="h-4 w-4 flex-shrink-0 mt-px" strokeWidth={1.7} />
              <span>{warning}</span>
            </div>
          )}
        </div>
      </BloomCard>

      <div className="mt-6">
        <LevelGroupsEditor tournament={t} disabled={locked} onChange={(next) => setup.mutate(next)} />
      </div>

      {!split && (
        <>
          <p className="ui-label mt-6 mb-2">{tr('Формат')}</p>
          <div className="flex flex-wrap gap-2">
            {FORMATS.map(([value, label]) => (
              <button
                key={value}
                type="button"
                disabled={busy || !isModerator}
                onClick={() => value !== t.format && save.mutate({ format: value })}
                className={cn(
                  'h-9 px-4 rounded-full text-[14px] font-semibold border disabled:opacity-70',
                  t.format === value ? 'bg-tg-accent text-tg-btn-text border-transparent' : 'border-tg-border text-tg-text',
                )}
              >
                {tr(label)}
              </button>
            ))}
          </div>
          {t.format === 'round_robin' && players.length > 1 && (
            <div className="mt-6">
              <PairsEditor
                players={players}
                pairs={plan.pairs}
                disabled={locked}
                onChange={(pairs) => setup.mutate({ groups: [], pairs })}
              />
            </div>
          )}
        </>
      )}

      <div className="mt-6">
        <MixedPairsOption
          value={opts.mixedPairs}
          maxParticipants={t.max_participants}
          onChange={(v) => {
            if (busy || !isModerator) return
            if (!v && !window.confirm(tr('Выключить микс-пары? Свободные места займут игроки из листа ожидания.'))) return
            save.mutate({ mixed: v })
          }}
        />
      </div>
      <div className="mt-6">
        <ScoreEntryOption value={opts.scoreEntry} onChange={(v) => !busy && isModerator && save.mutate({ scoreEntry: v })} />
      </div>

      {error && <p className="mt-4 text-[13px] text-red-400 text-center">{error}</p>}

      <div className="mt-auto pt-8 flex flex-col gap-3">
        <BloomButton
          disabled={locked || !groupsReady || confirmed < 4 || oddPairs || t.status !== 'registration'}
          onClick={() => start.mutate()}
        >
          {start.isPending ? tr('Запускаем…') : tr('Запустить турнир')}
        </BloomButton>
        <BloomButton tone="secondary" onClick={() => navigate(`/tournaments/${id}`)}>
          {tr('Подождать ещё')}
        </BloomButton>
      </div>
    </div>
  )
}
