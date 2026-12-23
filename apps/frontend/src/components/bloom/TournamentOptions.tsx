import { cn } from '@/lib/utils'
import { tr } from '@/i18n'

const REFUND_HOURS = [5, 8, 12, 24]

/**
 * Club default for a game without its own setting. Same as
 * REFUND_DEADLINE_HOURS / REFUND_DEADLINE_MORNING_HOURS on the Bloom server.
 */
export function defaultRefundHours(startTime: string): number {
  return startTime < '12' ? 24 : 5
}

export type ScoreEntry = 'participants' | 'organizer'

/** Read Bloom-only tournament options from format_settings. */
export function readBloomOptions(settings: Record<string, unknown> | undefined | null): {
  mixedPairs: boolean
  scoreEntry: ScoreEntry
  /** null: the club default for the start time */
  refundHours: number | null
} {
  const s = settings ?? {}
  return {
    mixedPairs: s.mixed_pairs === true,
    scoreEntry: s.score_entry === 'participants' ? 'participants' : 'organizer',
    refundHours: typeof s.refund_deadline_hours === 'number' ? s.refund_deadline_hours : null,
  }
}

/** Round limits per format, as validated by the backend. Null = rounds follow from the format. */
const ROUND_LIMITS: Partial<Record<string, { min: number; max: number; def: number }>> = {
  americano: { min: 1, max: 20, def: 6 },
  mexicano: { min: 2, max: 30, def: 6 },
  king_of_court: { min: 3, max: 40, def: 8 },
}

export function roundLimits(format: string) {
  return ROUND_LIMITS[format] ?? null
}

/** Rounds stored in format_settings, clamped to the format's limits. */
export function readRounds(format: string, settings: Record<string, unknown> | undefined | null): number | null {
  const lim = roundLimits(format)
  if (!lim) return null
  const raw = Number((settings ?? {}).rounds)
  if (!Number.isFinite(raw)) return lim.def
  return Math.min(lim.max, Math.max(lim.min, Math.round(raw)))
}

/** Settings that mean something only for one format; the rest belong to the game. */
const FORMAT_ONLY_SETTINGS = [
  'rounds',
  'points_per_match',
  'round_duration_minutes',
  'rest_between_rounds_minutes',
  'points_to_win_round',
  'sets_to_win',
  'target_games',
  'seeding',
]

/**
 * Settings for a game that moves to another format: the price, payment link,
 * announcement and so on stay, the old format's own values give way to the
 * defaults of the new one (the server rejects some of them otherwise).
 */
export function settingsForFormat(format: string, settings: Record<string, unknown> | undefined | null): Record<string, unknown> {
  const kept = Object.fromEntries(Object.entries(settings ?? {}).filter(([key]) => !FORMAT_ONLY_SETTINGS.includes(key)))
  // A short match suits every format; 90 minutes (fixed pairs) is too long for Americano.
  if (Number(kept.match_duration_minutes) > 60) delete kept.match_duration_minutes
  const rounds = readRounds(format, settings)
  return rounds === null ? kept : { ...kept, rounds }
}

export function RoundsOption({ format, value, onChange }: { format: string; value: number; onChange: (v: number) => void }) {
  const lim = roundLimits(format)
  if (!lim) return null
  const step = (d: number) => onChange(Math.min(lim.max, Math.max(lim.min, value + d)))
  const btn = 'w-10 h-10 rounded-full border border-tg-border text-tg-text text-[20px] font-bold leading-none disabled:opacity-30'
  return (
    <div className="rounded-[14px] border border-tg-border bg-tg-card px-4 py-3.5 flex items-center gap-3">
      <div className="flex-1 min-w-0">
        <p className="text-tg-text font-semibold text-[15px]">{tr('Раунды')}</p>
        <p className="text-tg-muted text-[12px] leading-snug mt-0.5">
          {tr('Можно завершить турнир раньше, прямо во время игры')}
        </p>
      </div>
      <button type="button" aria-label={tr('Меньше раундов')} className={btn} disabled={value <= lim.min} onClick={() => step(-1)}>−</button>
      <span className="w-8 text-center text-tg-text font-extrabold text-[18px] tabular-nums" aria-live="polite">{value}</span>
      <button type="button" aria-label={tr('Больше раундов')} className={btn} disabled={value >= lim.max} onClick={() => step(1)}>+</button>
    </div>
  )
}

export function BloomSwitch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className="w-12 h-7 flex-shrink-0 rounded-full p-[3px] flex transition-colors"
      style={{
        background: checked ? 'var(--bloom-fill)' : 'var(--bloom-selected)',
        boxShadow: checked ? 'inset 0 0 0 1.5px var(--bloom-fill-border)' : 'inset 0 0 0 1px var(--bloom-border)',
        justifyContent: checked ? 'flex-end' : 'flex-start',
      }}
    >
      <span className="w-[22px] h-[22px] rounded-full" style={{ background: checked ? 'var(--bloom-on-accent)' : 'var(--bloom-faint)' }} />
    </button>
  )
}

export function MixedPairsOption({
  value,
  onChange,
  maxParticipants,
}: {
  value: boolean
  onChange: (v: boolean) => void
  maxParticipants?: number
}) {
  const half = maxParticipants ? Math.floor(maxParticipants / 2) : null
  return (
    <div className="rounded-[14px] border border-tg-border bg-tg-card px-4 py-3.5 flex items-center gap-3">
      <div className="flex-1 min-w-0">
        <p className="text-tg-text font-semibold text-[15px]">{tr('Микс-пары')}</p>
        <p className="text-tg-muted text-[12px] leading-snug mt-0.5">
          {tr('В каждой паре девушка и парень.')}
          {half ? ` ${tr('{n} мест для девушек, {n} для парней.', { n: half })}` : ''} {tr('Можно выключить до старта')}
        </p>
      </div>
      <BloomSwitch checked={value} onChange={onChange} label={tr('Микс-пары')} />
    </div>
  )
}

export function ScoreEntryOption({ value, onChange }: { value: ScoreEntry; onChange: (v: ScoreEntry) => void }) {
  const checked = value === 'participants'
  return (
    <div className="rounded-[14px] border border-tg-border bg-tg-card px-4 py-3.5 flex items-center gap-3">
      <div className="flex-1 min-w-0">
        <p className="text-tg-text font-semibold text-[15px]">{tr('Игроки вносят счёт')}</p>
        <p className="text-tg-muted text-[12px] leading-snug mt-0.5">
          {checked ? tr('Каждый вносит счёт своих матчей') : tr('Счёт вносят только организатор и админы')}
        </p>
      </div>
      <BloomSwitch
        checked={checked}
        onChange={(on) => onChange(on ? 'participants' : 'organizer')}
        label={tr('Игроки вносят счёт')}
      />
    </div>
  )
}

/** How long before the start a player can still leave and get the money back. */
export function RefundDeadlineOption({
  hours,
  startTime,
  onChange,
}: {
  hours: number | null
  startTime: string
  onChange: (v: number | null) => void
}) {
  const standard = defaultRefundHours(startTime)
  const value = hours ?? standard
  const options = REFUND_HOURS.includes(value) ? REFUND_HOURS : [...REFUND_HOURS, value].sort((a, b) => a - b)
  return (
    <div className="rounded-[14px] border border-tg-border bg-tg-card px-4 py-3.5">
      <p className="text-tg-text font-semibold text-[15px]">{tr('Отказ с возвратом денег')}</p>
      <p className="text-tg-muted text-[12px] leading-snug mt-0.5">
        {tr('Кто откажется позже чем за {n} ч до начала, деньги обратно не получит. Действует при оплате в приложении.', { n: value })}{' '}
        {tr('Обычно 24 ч для игр до полудня и 5 ч для остальных.')}
      </p>
      <div className="flex gap-1.5 mt-3" role="radiogroup" aria-label={tr('Отказ с возвратом денег')}>
        {options.map((h) => (
          <button
            key={h}
            type="button"
            role="radio"
            aria-checked={h === value}
            onClick={() => onChange(h === standard ? null : h)}
            className={cn(
              'flex-1 h-10 rounded-[10px] text-[14px] font-bold border',
              h === value ? 'bg-tg-accent text-tg-btn-text border-transparent' : 'text-tg-muted border-tg-border',
            )}
          >
            {tr('{n} ч', { n: h })}
          </button>
        ))}
      </div>
    </div>
  )
}
