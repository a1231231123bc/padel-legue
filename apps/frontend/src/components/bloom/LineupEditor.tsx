import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeftRight } from 'lucide-react'
import { useState } from 'react'

import { BloomButton } from '@/components/bloom/BloomActionBar'
import { BloomSheet } from '@/components/bloom/BloomSheet'
import { tr } from '@/i18n'
import { tournamentsApi, type Tournament, type TournamentMatch } from '@/lib/api'
import { cn } from '@/lib/utils'
import { matchScore } from '@/pages/tournament-detail/utils'

/** Pairs stay the same all evening: only whole pairs change places. */
const FIXED_PAIRS = ['round_robin', 'escalera', 'doubles_matches']
const EDITABLE = [...FIXED_PAIRS, 'americano', 'mexicano', 'king_of_court']

type Pair = [number, number]
interface Slot {
  id: number
  court: number | null
  teams: [Pair, Pair]
}
/** One tappable place. */
type Place =
  | { kind: 'court'; match: number }
  | { kind: 'pair'; match: number; team: 0 | 1 }
  | { kind: 'player'; match: number; team: 0 | 1; seat: 0 | 1 }
  | { kind: 'bench'; seat: number }

const same = (a: Place, b: Place) => JSON.stringify(a) === JSON.stringify(b)
/** Only places of one layer swap: a player on the bench is still a player. */
const layer = (p: Place) => (p.kind === 'bench' ? 'player' : p.kind)
const pairKey = (p: Pair) => [...p].sort((a, b) => a - b).join('+')
const matchKey = (s: Slot) => s.teams.map(pairKey).sort().join(':')

function toSlots(matches: TournamentMatch[]): Slot[] | null {
  const slots: Slot[] = []
  for (const m of matches) {
    const ids = [m.team1_player1?.id, m.team1_player2?.id, m.team2_player1?.id, m.team2_player2?.id]
    if (ids.some((id) => id == null)) return null
    const [a, b, c, d] = ids as number[]
    slots.push({ id: m.id, court: m.court_number, teams: [[a, b], [c, d]] })
  }
  return slots
}

/**
 * Bloom: the organizer changes who plays whom, and on which court, in the round
 * being played. Tap one place, then another: they swap. `tournament` holds one
 * level group's matches in a split game.
 */
export function LineupEditor({ tournament, groupNo }: { tournament: Tournament; groupNo?: number }) {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<{ matches: TournamentMatch[]; slots: Slot[]; bench: number[] } | null>(null)
  const [picked, setPicked] = useState<Place | null>(null)

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['tournament', String(tournament.id)] })
    queryClient.invalidateQueries({ queryKey: ['tournaments'] })
  }
  const { mutate: save, isPending, error, reset } = useMutation({
    mutationFn: (payload: Parameters<typeof tournamentsApi.setLineup>[2]) =>
      tournamentsApi.setLineup(tournament.id, draft!.matches[0].round, payload),
    onSuccess: () => {
      setDraft(null)
      refresh()
    },
    onError: refresh,
  })

  const all = tournament.matches ?? []
  const unfinished = all.filter((m) => m.status !== 'completed').map((m) => m.round)
  if (tournament.status !== 'active' || !EDITABLE.includes(tournament.format) || unfinished.length === 0) return null
  const round = Math.min(...unfinished)
  const current = all.filter((m) => m.round === round).sort((a, b) => a.match_number - b.match_number)
  const initial = toSlots(current)
  if (!initial) return null

  const fixed = FIXED_PAIRS.includes(tournament.format)
  const names = new Map<number, string>()
  const addName = (u: TournamentMatch['team1_player1']) =>
    u && names.set(u.id, `${u.first_name} ${u.last_name ?? ''}`.trim())
  for (const p of tournament.participants ?? []) addName(p.user)
  for (const m of all) [m.team1_player1, m.team1_player2, m.team2_player1, m.team2_player2].forEach(addName)

  const open = () => {
    const playing = new Set(initial.flatMap((s) => s.teams.flat()))
    const bench = fixed
      ? []
      : (tournament.participants ?? [])
          .filter((p) => p.status === 'confirmed' && (groupNo == null || p.group_no === groupNo))
          .map((p) => p.user.id)
          .filter((id) => !playing.has(id))
    reset()
    setPicked(null)
    setDraft({ matches: current, slots: initial, bench })
  }

  const swap = (a: Place, b: Place) => {
    if (!draft) return
    const slots: Slot[] = structuredClone(draft.slots)
    const bench = [...draft.bench]
    if (a.kind === 'court' && b.kind === 'court') {
      const court = slots[a.match].court
      slots[a.match].court = slots[b.match].court
      slots[b.match].court = court
      slots.sort((x, y) => (x.court ?? 0) - (y.court ?? 0))
    } else if (a.kind === 'pair' && b.kind === 'pair') {
      const pair = slots[a.match].teams[a.team]
      slots[a.match].teams[a.team] = slots[b.match].teams[b.team]
      slots[b.match].teams[b.team] = pair
    } else if ((a.kind === 'player' || a.kind === 'bench') && (b.kind === 'player' || b.kind === 'bench')) {
      const list = (p: typeof a): number[] => (p.kind === 'bench' ? bench : slots[p.match].teams[p.team])
      const player = list(a)[a.seat]
      list(a)[a.seat] = list(b)[b.seat]
      list(b)[b.seat] = player
    }
    setDraft({ ...draft, slots, bench })
  }

  const tap = (place: Place) => {
    if (isPending) return
    if (picked && same(picked, place)) return setPicked(null)
    if (!picked || layer(picked) !== layer(place)) return setPicked(place)
    swap(picked, place)
    setPicked(null)
  }

  const before = new Map((draft ? toSlots(draft.matches) ?? [] : []).map((s) => [s.id, s]))
  const changed = !!draft?.slots.some((s) => {
    const was = before.get(s.id)
    return !was || was.court !== s.court || matchKey(was) !== matchKey(s)
  })
  // Other players mean another match: a result that is already in goes away.
  const erased = (draft?.matches ?? []).filter((m) => {
    const now = draft?.slots.find((s) => s.id === m.id)
    const was = before.get(m.id)
    return m.status !== 'scheduled' && now && was && matchKey(was) !== matchKey(now)
  })
  const hasCourts = !!draft && draft.slots.length > 1 && draft.slots.every((s) => s.court != null)
  const detail = (error as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail
  const close = () => !isPending && setDraft(null)

  const chip = (place: Place, label: string, key?: number) => (
    <button
      key={key}
      type="button"
      aria-pressed={!!picked && same(picked, place)}
      onClick={() => tap(place)}
      className={cn(
        'w-full min-h-[40px] rounded-[10px] border px-2 py-1.5 text-[14px] font-semibold leading-tight text-center break-words',
        picked && same(picked, place)
          ? 'bg-[#8F2752] text-[#FFF3EE] border-[#C4587F]'
          : 'border-[#6E3A4C] text-tg-text active:opacity-70',
      )}
    >
      {label}
    </button>
  )
  const name = (id: number) => names.get(id) || '—'

  return (
    <>
      <BloomButton tone="secondary" size="md" className="mt-4" onClick={open}>
        <ArrowLeftRight className="h-4 w-4" strokeWidth={2} />
        {tr('Изменить пары в раунде {n}', { n: round })}
      </BloomButton>
      {draft && (
        <BloomSheet onClose={close}>
          <p className="text-tg-text text-base font-bold">{tr('Раунд {n}: кто с кем играет?', { n: draft.matches[0].round })}</p>
          <p className="text-tg-muted text-[13px] mt-1">
            {fixed
              ? tr('Нажмите на пару, затем на другую: они поменяются местами. Сами пары в этом формате постоянные.')
              : tr('Нажмите на игрока, затем на другого: они поменяются местами.')}
            {hasCourts ? ` ${tr('Так же меняются корты.')}` : ''}
          </p>
          <div className="flex flex-col gap-3 mt-4">
            {draft.slots.map((s, i) => {
              const courtPlace: Place = { kind: 'court', match: i }
              const courtPicked = !!picked && same(picked, courtPlace)
              const result = draft.matches.find((m) => m.id === s.id)
              const keepsScore = result?.status === 'completed' && !erased.includes(result)
              return (
                <div key={s.id} className="rounded-[14px] border border-tg-border p-3">
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <button
                      type="button"
                      disabled={!hasCourts}
                      aria-pressed={courtPicked}
                      onClick={() => tap(courtPlace)}
                      className={cn(
                        'min-h-[36px] px-3 rounded-full border text-[13px] font-bold',
                        courtPicked
                          ? 'bg-[#8F2752] text-[#FFF3EE] border-[#C4587F]'
                          : hasCourts
                            ? 'border-[#6E3A4C] text-tg-text active:opacity-70'
                            : 'border-transparent text-tg-text',
                      )}
                    >
                      {tr('Корт')} {s.court ?? i + 1}
                    </button>
                    {keepsScore && result.score_team1 != null && (
                      <span className="text-[12px] text-tg-muted tabular-nums">
                        {matchScore(result)}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {([0, 1] as const).map((team) => (
                      <div key={team} className={cn('flex-1 min-w-0 flex flex-col gap-1.5', team === 1 && 'order-last')}>
                        {fixed
                          ? chip({ kind: 'pair', match: i, team }, s.teams[team].map(name).join(' + '))
                          : ([0, 1] as const).map((seat) =>
                              chip({ kind: 'player', match: i, team, seat }, name(s.teams[team][seat]), seat),
                            )}
                      </div>
                    ))}
                    <span className="text-[12px] text-tg-muted shrink-0">vs</span>
                  </div>
                </div>
              )
            })}
            {draft.bench.length > 0 && (
              <div className="rounded-[14px] border border-dashed border-tg-border p-3">
                <p className="text-[13px] text-tg-muted mb-2">{tr('Отдыхают в этом раунде')}</p>
                <div className="grid grid-cols-2 gap-1.5">
                  {draft.bench.map((id, seat) => chip({ kind: 'bench', seat }, name(id), seat))}
                </div>
              </div>
            )}
          </div>
          {erased.map((m) => (
            <p key={m.id} role="status" className="text-[#EBC2A6] text-[13px] mt-3">
              {m.score_team1 != null && m.score_team2 != null
                ? tr('Счёт {score} будет удалён: в этом матче теперь другие игроки. После игры внесите новый.', {
                    score: matchScore(m),
                  })
                : tr('Результат матча будет удалён: в нём теперь другие игроки.')}
            </p>
          ))}
          {error && (
            <p role="alert" className="text-red-400 text-sm mt-3">
              {typeof detail === 'string' ? detail : tr('Не получилось сохранить. Попробуйте ещё раз.')}
            </p>
          )}
          <BloomButton
            size="md"
            className="mt-4"
            disabled={!changed || isPending}
            onClick={() =>
              save({
                group_no: groupNo,
                matches: draft.slots.map((s) => ({
                  id: s.id, court_number: s.court, team1: s.teams[0], team2: s.teams[1],
                })),
                drop_score_ids: erased.map((m) => m.id),
              })
            }
          >
            {isPending ? '...' : tr('Сохранить')}
          </BloomButton>
          <BloomButton tone="secondary" size="md" className="mt-2.5" onClick={close} disabled={isPending}>
            {tr('Отмена')}
          </BloomButton>
        </BloomSheet>
      )}
    </>
  )
}
