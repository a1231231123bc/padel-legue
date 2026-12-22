import { useState } from 'react'
import { ArrowRight, Info, X } from 'lucide-react'
import type { LevelGroup, Tournament, TournamentFormat, TournamentParticipant, TournamentSetup } from '@/lib/api'
import { cn } from '@/lib/utils'
import {
  groupProblem,
  groupRounds,
  placedPlayers,
  restingPlayers,
  setupOf,
  splitByLevel,
  type GroupDraft,
} from '@/lib/levelGroups'
import { BloomCard } from './Ornaments'
import { BloomSwitch } from './TournamentOptions'
import { tr } from '@/i18n'

const FORMATS: Array<[TournamentFormat, string]> = [
  ['americano', 'Американо'],
  ['mexicano', 'Мексикано'],
  ['king_of_court', 'Король корта'],
  ['round_robin', 'Фикс-пары'],
]

const fullName = (p: TournamentParticipant) => `${p.user.first_name} ${p.user.last_name ?? ''}`.trim()

function Chip({ on, className, ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement> & { on: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      {...rest}
      className={cn(
        'h-9 rounded-full text-[14px] font-semibold border',
        on ? 'bg-tg-accent text-tg-btn-text border-transparent' : 'border-tg-border text-tg-text',
        className,
      )}
    />
  )
}

interface EditorProps {
  tournament: Tournament
  disabled: boolean
  onChange: (setup: TournamentSetup) => void
}

/** Fixed pairs: tap two players to pair them, the rest are paired at random. */
export function PairsEditor({
  players,
  pairs,
  disabled,
  onChange,
}: {
  players: TournamentParticipant[]
  pairs: Array<[number, number]>
  disabled: boolean
  onChange: (pairs: Array<[number, number]>) => void
}) {
  const [picked, setPicked] = useState<number | null>(null)
  const byId = new Map(players.map((p) => [p.user.id, p]))
  const mine = pairs.filter(([a, b]) => byId.has(a) && byId.has(b))
  const paired = new Set(mine.flat())
  const free = players.filter((p) => !paired.has(p.user.id))
  const first = free.some((p) => p.user.id === picked) ? picked : null

  function tap(id: number) {
    if (first === null) setPicked(id)
    else {
      setPicked(null)
      if (first !== id) onChange([...pairs, [first, id]])
    }
  }

  return (
    <div>
      <p className="ui-label mb-1">{tr('Пары')}</p>
      <p className="text-tg-muted text-[12px] leading-snug mb-2">
        {free.length > 1
          ? tr('Нажмите на двух игроков, чтобы поставить их в пару. Остальных приложение соединит случайно.')
          : tr('Все пары собраны.')}
      </p>
      {mine.map(([a, b]) => (
        <div key={a} className="flex items-center gap-2 py-2 border-b border-tg-border text-[14px] text-tg-text">
          <span className="flex-1 min-w-0 font-semibold">
            {fullName(byId.get(a)!)} + {fullName(byId.get(b)!)}
          </span>
          <button
            type="button"
            disabled={disabled}
            aria-label={tr('Разбить пару: {a} и {b}', { a: fullName(byId.get(a)!), b: fullName(byId.get(b)!) })}
            onClick={() => onChange(pairs.filter(([x]) => x !== a))}
            className="w-9 h-9 inline-flex items-center justify-center text-tg-muted active:opacity-70"
          >
            <X className="h-4 w-4" strokeWidth={2} />
          </button>
        </div>
      ))}
      {free.length > 0 && (
        <div className="flex flex-wrap gap-2 mt-2.5">
          {free.map((p) => (
            <Chip key={p.user.id} on={first === p.user.id} disabled={disabled} onClick={() => tap(p.user.id)} className="px-3.5">
              {fullName(p)}
            </Chip>
          ))}
        </div>
      )}
    </div>
  )
}

/** «Разделить по уровням» on the start screen, with one card per group. */
export function LevelGroupsEditor({ tournament, disabled, onChange }: EditorProps) {
  const setup = setupOf(tournament)
  const split = setup.groups.length > 0
  const players = placedPlayers(tournament)
  const possible = tournament.courts_count >= 2

  function toggle(on: boolean) {
    if (disabled) return
    if (on) onChange(splitByLevel(tournament))
    else if (window.confirm(tr('Убрать группы? Все будут играть вместе.'))) onChange({ groups: [], pairs: setup.pairs })
  }

  const patch = (index: number, change: Partial<GroupDraft>) =>
    onChange({ ...setup, groups: setup.groups.map((g, i) => (i === index ? { ...g, ...change } : g)) })

  function moveCourt(court: number, to: number) {
    onChange({
      ...setup,
      groups: setup.groups.map((g, i) => ({
        ...g,
        court_numbers: i === to ? [...g.court_numbers, court].sort((a, b) => a - b) : g.court_numbers.filter((c) => c !== court),
      })),
    })
  }

  function movePlayer(id: number, to: number) {
    onChange({
      groups: setup.groups.map((g, i) => ({
        ...g,
        user_ids: i === to ? [...g.user_ids, id] : g.user_ids.filter((x) => x !== id),
      })),
      pairs: setup.pairs.filter((pair) => !pair.includes(id)),
    })
  }

  return (
    <div>
      <div className="rounded-[14px] border border-tg-border bg-tg-card px-4 py-3.5 flex items-center gap-3">
        <div className="flex-1 min-w-0">
          <p className="text-tg-text font-semibold text-[15px]">{tr('Разделить по уровням')}</p>
          <p className="text-tg-muted text-[12px] leading-snug mt-0.5">
            {possible
              ? tr('Группы играют на своих кортах и не пересекаются. У каждой свой формат и своя таблица.')
              : tr('Нужно минимум 2 корта.')}
          </p>
        </div>
        {(possible || split) && <BloomSwitch checked={split} onChange={toggle} label={tr('Разделить по уровням')} />}
      </div>

      {setup.groups.map((g, i) => (
        <GroupCard
          key={i}
          group={g}
          players={players.filter((p) => g.user_ids.includes(p.user.id))}
          pairs={setup.pairs}
          courts={Array.from({ length: tournament.courts_count }, (_, c) => c + 1)}
          canTakeCourt={(court) =>
            !setup.groups.some((other) => other.court_numbers.length === 1 && other.court_numbers[0] === court)}
          otherName={setup.groups[1 - i]?.name ?? ''}
          disabled={disabled}
          onPatch={(change) => patch(i, change)}
          onTakeCourt={(court) => moveCourt(court, i)}
          onMovePlayer={(id) => movePlayer(id, 1 - i)}
          onPairs={(pairs) => onChange({ ...setup, pairs })}
        />
      ))}
    </div>
  )
}

function GroupCard({
  group,
  players,
  pairs,
  courts,
  canTakeCourt,
  otherName,
  disabled,
  onPatch,
  onTakeCourt,
  onMovePlayer,
  onPairs,
}: {
  group: GroupDraft
  players: TournamentParticipant[]
  pairs: Array<[number, number]>
  courts: number[]
  canTakeCourt: (court: number) => boolean
  otherName: string
  disabled: boolean
  onPatch: (change: Partial<GroupDraft>) => void
  onTakeCourt: (court: number) => void
  onMovePlayer: (userId: number) => void
  onPairs: (pairs: Array<[number, number]>) => void
}) {
  // Invited players haven't answered yet and are not in the draw.
  const count = players.filter((p) => p.status === 'confirmed').length
  const courtCount = group.court_numbers.length
  const problem = groupProblem(group.format, courtCount, count)
  const resting = problem ? 0 : restingPlayers(group.format, courtCount, count)
  const rounds = groupRounds(group, count)
  const setRounds = (value: number) => onPatch({ rounds: Math.min(rounds.max, Math.max(rounds.min, value)) })
  const stepper = 'w-9 h-9 rounded-full border border-tg-border text-tg-text text-[18px] font-bold leading-none disabled:opacity-30'

  return (
    <BloomCard label={`${group.name} · ${count}`} className="mt-9">
      <div className="flex flex-col gap-4">
        <label className="block">
          <span className="ui-label block mb-1.5">{tr('Название, его увидят игроки')}</span>
          <input
            key={group.name}
            type="text"
            defaultValue={group.name}
            maxLength={30}
            disabled={disabled}
            onBlur={(e) => {
              const name = e.target.value.trim()
              if (!name) e.target.value = group.name
              else if (name !== group.name) onPatch({ name })
            }}
            className="w-full h-11 bg-tg-secondary border border-tg-border rounded-[12px] px-3 text-tg-text text-[16px] outline-none focus:border-tg-accent/50"
          />
        </label>

        <div>
          <p className="ui-label mb-2">{tr('Формат')}</p>
          <div className="flex flex-wrap gap-2">
            {FORMATS.map(([value, label]) => (
              <Chip
                key={value}
                on={group.format === value}
                disabled={disabled}
                onClick={() => value !== group.format && onPatch({ format: value, rounds: null })}
                className="px-3.5"
              >
                {tr(label)}
              </Chip>
            ))}
          </div>
        </div>

        <div>
          <p className="ui-label mb-2">{tr('Корты')}</p>
          <div className="flex flex-wrap gap-2">
            {courts.map((court) => {
              const on = group.court_numbers.includes(court)
              return (
                <Chip
                  key={court}
                  on={on}
                  aria-label={`${tr('Корт')} ${court}`}
                  disabled={disabled || (!on && !canTakeCourt(court))}
                  onClick={() => !on && onTakeCourt(court)}
                  className="w-11 disabled:opacity-40"
                >
                  {court}
                </Chip>
              )
            })}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <p className="flex-1 min-w-0 text-tg-text font-semibold text-[14px] leading-snug">
            {group.format === 'round_robin' ? tr('Сколько раз встречаются пары') : tr('Раунды')}
          </p>
          <button type="button" aria-label={tr('Меньше')} className={stepper} disabled={disabled || rounds.value <= rounds.min} onClick={() => setRounds(rounds.value - 1)}>−</button>
          <span className="w-7 text-center text-tg-text font-bold text-[16px] tabular-nums">{rounds.value}</span>
          <button type="button" aria-label={tr('Больше')} className={stepper} disabled={disabled || rounds.value >= rounds.max} onClick={() => setRounds(rounds.value + 1)}>+</button>
        </div>

        <div>
          <p className="ui-label mb-1">{tr('Игроки')}</p>
          {players.length === 0 && <p className="text-tg-muted text-[13px]">{tr('Пока никого. Перенесите игроков из другой группы.')}</p>}
          {players.map((p) => (
            <div key={p.user.id} className="flex items-center gap-2 py-1.5 border-b border-tg-border last:border-b-0">
              <span className="flex-1 min-w-0 truncate text-tg-text text-[14px] font-semibold">
                {fullName(p)}
                <span className="text-tg-muted"> · {p.user.level}</span>
                {p.status === 'invited' && <span className="text-tg-muted font-normal"> {tr('· приглашён')}</span>}
              </span>
              <button
                type="button"
                disabled={disabled}
                aria-label={tr('Перенести: {name} в «{group}»', { name: fullName(p), group: otherName })}
                onClick={() => onMovePlayer(p.user.id)}
                className="h-9 px-2 inline-flex items-center gap-1 text-[12px] text-tg-muted active:opacity-70"
              >
                <ArrowRight className="h-3.5 w-3.5 shrink-0" strokeWidth={2} />
                <span className="truncate max-w-[96px]">{otherName}</span>
              </button>
            </div>
          ))}
        </div>

        {group.format === 'round_robin' && players.length > 1 && (
          <PairsEditor players={players} pairs={pairs} disabled={disabled} onChange={onPairs} />
        )}

        {(problem || resting > 0) && (
          <p className="flex gap-2 text-[12px] text-tg-muted leading-snug">
            <Info className="h-4 w-4 shrink-0 mt-px" strokeWidth={1.7} />
            {problem ?? tr('Мест на кортах меньше, чем игроков: в каждом раунде отдыхают {n}.', { n: resting })}
          </p>
        )}
      </div>
    </BloomCard>
  )
}

/** Switch between groups on the matches and table tabs. */
export function GroupTabs({ groups, value, onChange }: { groups: LevelGroup[]; value: number; onChange: (no: number) => void }) {
  return (
    <div className="flex gap-1 p-1 mb-4 rounded-[14px] border border-tg-border bg-tg-card">
      {groups.map((g) => (
        <button
          key={g.no}
          type="button"
          aria-pressed={g.no === value}
          onClick={() => onChange(g.no)}
          className={cn(
            'flex-1 min-w-0 h-10 px-2 rounded-[10px] text-[14px] font-bold truncate',
            g.no === value ? 'bg-tg-accent text-tg-btn-text' : 'text-tg-muted',
          )}
        >
          {g.name}
        </button>
      ))}
    </div>
  )
}
