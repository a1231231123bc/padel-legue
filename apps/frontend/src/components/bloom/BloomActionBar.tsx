import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

/** Canvas buttons: filled berry pill (primary) or cream outlined pill (secondary). */
export function bloomButtonClass(tone: 'accent' | 'secondary', size: 'lg' | 'md' = 'lg') {
  return cn(
    'w-full flex items-center justify-center gap-2 rounded-full font-bold tracking-[0.02em] active:opacity-80 disabled:opacity-50',
    size === 'lg' ? 'h-[52px] text-[16px]' : 'h-[46px] text-[15px]',
    tone === 'accent'
      ? 'bg-[#8F2752] text-[#FFF3EE] border-[1.5px] border-[#C4587F]'
      : 'bg-transparent text-[#F0DFD8] border border-[#D2BCBC]',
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
        className="fixed left-0 right-0 bottom-0 z-[60] max-w-md mx-auto px-5 pt-3 bg-[linear-gradient(to_top,#421826_70%,rgba(66,24,38,0))]"
        style={{ paddingBottom: 'calc(env(safe-area-inset-bottom, 0px) + 14px)' }}
      >
        <button type="button" onClick={onClick} disabled={disabled} className={bloomButtonClass(tone)}>
          {disabled ? '...' : label}
        </button>
        {secondary ? (
          <button type="button" onClick={secondary.onClick} disabled={secondary.disabled} className={cn(bloomButtonClass('secondary'), 'mt-2.5')}>
            {secondary.disabled ? '...' : secondary.label}
          </button>
        ) : null}
        {note ? <p className="mt-2 text-center text-[13px] text-[#D2BCBC]">{note}</p> : null}
      </div>
    </>
  )
}
