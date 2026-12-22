import { tr } from '@/i18n'

export type ScoreEntry = 'participants' | 'organizer'

/** Read Bloom-only tournament options from format_settings. */
export function readBloomOptions(settings: Record<string, unknown> | undefined | null): {
  mixedPairs: boolean
  scoreEntry: ScoreEntry
} {
  const s = settings ?? {}
  return {
    mixedPairs: s.mixed_pairs === true,
    scoreEntry: s.score_entry === 'participants' ? 'participants' : 'organizer',
  }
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
        background: checked ? 'var(--bloom-fill, #8F2752)' : '#5E2A3C',
        boxShadow: checked ? 'inset 0 0 0 1.5px var(--bloom-fill-border, #C4587F)' : 'inset 0 0 0 1px #6E3A4C',
        justifyContent: checked ? 'flex-end' : 'flex-start',
      }}
    >
      <span className="w-[22px] h-[22px] rounded-full" style={{ background: checked ? '#FFF3EE' : '#BC9EA4' }} />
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
