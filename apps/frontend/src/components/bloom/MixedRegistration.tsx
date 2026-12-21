import type { Tournament } from '@/lib/api'
import { BloomCard } from './Ornaments'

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
  if (n <= 0) return 'Мест нет'
  const m = n % 100
  const m10 = n % 10
  if (m10 === 1 && m !== 11) return `Осталось ${n} место`
  if (m10 >= 2 && m10 <= 4 && (m < 10 || m >= 20)) return `Осталось ${n} места`
  return `Осталось ${n} мест`
}

function Row({ label, taken, half, waiting }: { label: string; taken: number; half: number; waiting: number }) {
  const pct = half > 0 ? Math.min(100, Math.round((taken / half) * 100)) : 0
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-tg-text font-semibold text-[15px]">{label}</span>
        <span className="text-tg-text font-semibold text-[14px] tabular-nums">{taken} из {half}</span>
      </div>
      <div className="mt-2 h-1.5 rounded-full bg-[#5E2A3C] overflow-hidden">
        <div className="h-full rounded-full" style={{ width: `${pct}%`, background: 'var(--bloom-accent, #F5689B)' }} />
      </div>
      <p className="mt-1.5 text-[12px] text-tg-muted">
        {placesLeft(half - taken)}
        {waiting > 0 ? ` · ${waiting} в листе ожидания` : ''}
      </p>
    </div>
  )
}

export function MixedRegistrationCard({ tournament }: { tournament: Tournament }) {
  const c = mixedCounts(tournament)
  return (
    <BloomCard label="Микс-пары" className="mt-6">
      <div className="flex flex-col gap-4">
        <Row label="Девушки" taken={c.women} half={c.half} waiting={c.womenWaiting} />
        <Row label="Парни" taken={c.men} half={c.half} waiting={c.menWaiting} />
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
    ['female', 'Девушка'],
    ['male', 'Парень'],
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
