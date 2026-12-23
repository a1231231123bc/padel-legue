import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { cn } from '@/lib/utils'

/**
 * The one Bloom button (canvas): filled berry pill or cream outlined pill.
 * Styles live in index.css (.bloom-btn-primary / .bloom-btn-secondary); the
 * same rules also restyle every generic accent/outlined button in the Bloom
 * build, so all buttons share one look.
 */
export function bloomButtonClass(tone: 'accent' | 'secondary', size: 'lg' | 'md' = 'lg') {
  return cn(
    'bloom-btn w-full',
    tone === 'accent' ? 'bloom-btn-primary' : 'bloom-btn-secondary',
    size === 'lg' ? 'h-[52px] text-[16px]' : 'h-[46px] text-[15px]',
  )
}

export function BloomButton({
  tone = 'accent',
  size = 'lg',
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: 'accent' | 'secondary'; size?: 'lg' | 'md' }) {
  return (
    <button type="button" {...rest} className={cn(bloomButtonClass(tone, size), className)}>
      {children}
    </button>
  )
}

/** In-page bottom action used instead of Telegram's MainButton on Bloom. */
export function BloomActionBar({
  label,
  tone,
  onClick,
  disabled,
  note,
  secondary,
}: {
  label: ReactNode
  tone: 'accent' | 'secondary'
  onClick: () => void
  disabled?: boolean
  note?: ReactNode
  /** Optional outlined button under the main one. */
  secondary?: { label: ReactNode; onClick: () => void; disabled?: boolean }
}) {
  return (
    <>
      <div className={secondary ? 'h-44' : 'h-28'} aria-hidden />
      <div
        className="fixed left-0 right-0 bottom-0 z-[60] max-w-md mx-auto px-5 pt-3 bg-[linear-gradient(to_top,var(--bloom-bar)_70%,var(--bloom-bar-clear))]"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom, 0px) + 14px)' }}
      >
        <BloomButton tone={tone} onClick={onClick} disabled={disabled}>
          {disabled ? '...' : label}
        </BloomButton>
        {secondary ? (
          <BloomButton tone="secondary" onClick={secondary.onClick} disabled={secondary.disabled} className="mt-2.5">
            {secondary.disabled ? '...' : secondary.label}
          </BloomButton>
        ) : null}
        {note ? <p className="mt-2 text-center text-[13px] text-[color:var(--bloom-muted)]">{note}</p> : null}
      </div>
    </>
  )
}
