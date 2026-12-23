import type { Tournament } from '@/lib/api'
import { BloomCard } from './Ornaments'
import { tr, getLang } from '@/i18n'

export type Gender = 'female' | 'male'

export interface MixedCounts {
  half: number
  women: number
  men: number
  womenWaiting: number
  menWaiting: number
}

/** Places and wait lists per gender for a mixed-pairs tournament. */
export function mixedCounts(t: Tournament): MixedCounts {
  const half = Math.floor(t.max_participants / 2)
  let women = 0
  let men = 0
  let womenWaiting = 0
  let menWaiting = 0
  for (const p of t.participants ?? []) {
    const g = p.user.gender
    const waiting = p.status === 'waitlisted'
    if (g === 'female') {
      if (waiting) womenWaiting += 1
      else women += 1
    } else if (g === 'male') {
      if (waiting) menWaiting += 1
      else men += 1
    }
  }
  return { half, women, men, womenWaiting, menWaiting }
}

function placesLeft(n: number): string {
  if (n <= 0) return tr('Мест нет')
  const m = n % 100
  const m10 = n % 10
  if (getLang() === 'en') return `${n} ${n === 1 ? 'spot' : 'spots'} left`
  if (m10 === 1 && m !== 11) return `Осталось ${n} место`
  if (m10 >= 2 && m10 <= 4 && (m < 10 || m >= 20)) return `Осталось ${n} места`
  return `Осталось ${n} мест`
}

function Row({ label, taken, half, waiting, color }: { label: string; taken: number; half: number; waiting: number; color: string }) {
  const pct = half > 0 ? Math.min(100, Math.round((taken / half) * 100)) : 0
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-tg-text font-bold text-[15px]">{label}</span>
        <span className="text-tg-text font-bold text-[14px] tabular-nums">{tr('{a} из {b}', { a: taken, b: half })}</span>
      </div>
      <div className="mt-1.5 h-1.5 rounded-full bg-[color:var(--bloom-border)] overflow-hidden">
        <div className="h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
      </div>
      <p className="mt-1.5 text-[13px] text-tg-muted">
        {placesLeft(half - taken)}
        {waiting > 0 ? ` · ${tr('{n} в листе ожидания', { n: waiting })}` : ''}
      </p>
    </div>
  )
}

export function MixedRegistrationCard({ tournament }: { tournament: Tournament }) {
  const c = mixedCounts(tournament)
  return (
    <BloomCard label={tr('Микс-пары')} className="mt-9">
      <div className="flex flex-col gap-3.5">
        <Row label={tr('Девушки')} taken={c.women} half={c.half} waiting={c.womenWaiting} color="var(--bloom-accent)" />
        <Row label={tr('Парни')} taken={c.men} half={c.half} waiting={c.menWaiting} color="var(--bloom-faint)" />
      </div>
    </BloomCard>
  )
}

export function GenderPicker({
  value,
  onChange,
  disabled,
}: {
  value: Gender | null | undefined
  onChange: (g: Gender) => void
  disabled?: boolean
}) {
  const options: Array<[Gender, string]> = [
    ['female', tr('Девушка')],
    ['male', tr('Парень')],
  ]
  return (
    <div className="flex gap-2">
      {options.map(([g, label]) => (
        <button
          key={g}
          type="button"
          disabled={disabled}
          aria-pressed={value === g}
          onClick={() => onChange(g)}
          className={
            value === g
              ? 'flex-1 h-11 rounded-full bg-tg-accent text-tg-btn-text font-semibold text-[15px] disabled:opacity-60'
              : 'flex-1 h-11 rounded-full border border-tg-border text-tg-text font-semibold text-[15px] disabled:opacity-60'
          }
        >
          {label}
        </button>
      ))}
    </div>
  )
}
