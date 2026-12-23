import { LANGS, useLang } from '@/i18n'
import { usersApi } from '@/lib/api'
import { isBloom } from '@/lib/theme'
import { cn } from '@/lib/utils'

/** RU / EN segmented toggle. `compact` is the small pill used on onboarding. */
export function LanguageSwitcher({ compact = false, className }: { compact?: boolean; className?: string }) {
  const lang = useLang((s) => s.lang)
  const setLang = useLang((s) => s.setLang)

  const toggle = (
    <div
      role="radiogroup"
      aria-label="Language"
      className={cn(
        'inline-flex p-0.5 rounded-full border',
        isBloom ? 'border-[color:var(--bloom-border)] bg-[color:var(--bloom-deep)]' : 'border-tg-border bg-tg-secondary',
        compact ? '' : 'shrink-0',
      )}
    >
      {LANGS.map((l) => {
        const active = l.code === lang
        return (
          <button
            key={l.code}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => {
              if (active) return
              window.Telegram?.WebApp?.HapticFeedback?.selectionChanged()
              setLang(l.code)
              // the bot and notifications follow the same choice
              void usersApi.updateMe({ language: l.code }).catch(() => {})
            }}
            className={cn(
              'rounded-full font-bold uppercase tracking-wide transition-colors',
              compact ? 'px-2.5 py-1 text-[11px]' : 'px-3.5 py-1.5 text-xs',
              active
                ? isBloom
                  ? 'bg-[color:var(--bloom-fill)] text-[color:var(--bloom-on-accent)]'
                  : 'bg-tg-accent text-tg-btn-text'
                : 'text-tg-muted',
            )}
          >
            {l.code}
          </button>
        )
      })}
    </div>
  )

  if (compact) return <div className={className}>{toggle}</div>

  return (
    <div
      className={cn(
        'flex items-center gap-3',
        isBloom ? 'bg-[color:var(--bloom-card)] border border-[color:var(--bloom-border)] rounded-[14px] px-4 h-[54px]' : 'bg-[rgba(255,255,255,0.01)] border border-[rgba(142,142,147,0.3)] rounded-tg px-4 py-2.5',
        className,
      )}
    >
      <span className={cn('w-6 h-6 flex items-center justify-center text-base', isBloom ? '' : '')} aria-hidden>
        🌐
      </span>
      <span className={cn('flex-1 text-tg-text', isBloom ? 'text-[15px] font-semibold' : 'text-sm font-semibold')}>
        {lang === 'en' ? 'Language' : 'Язык'}
      </span>
      {toggle}
    </div>
  )
}
