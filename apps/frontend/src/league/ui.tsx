/**
 * Padel League shared primitives — screen shell, buttons, back button.
 * All league screens mount inside <PLScreen> which applies the `.pl-theme`
 * token scope and the dark background.
 */
import type { ButtonHTMLAttributes, ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { BackIcon } from './icons'

const RADIAL_BG = 'radial-gradient(1200px 600px at 20% -5%, #16181F 0%, #0B0C0F 55%)'
// Welcome screen gets a warm brand glow at the top, per the design.
const GLOW_BG = 'linear-gradient(180deg, #1A0E10 0%, #0B0C0F 46%)'

export function PLScreen({
  children,
  glow = false,
  background,
  className,
}: {
  children: ReactNode
  glow?: boolean
  /** Full-screen background override (e.g. the brand gradient on done screens). */
  background?: string
  className?: string
}) {
  return (
    <div
      className="pl-theme min-h-screen w-full"
      style={{ background: background ?? (glow ? GLOW_BG : RADIAL_BG) }}
    >
      <div
        className={cn('mx-auto flex min-h-screen w-full max-w-md flex-col px-6', className)}
        style={{
          paddingTop: 'calc(env(safe-area-inset-top, 0px) + 16px)',
          paddingBottom: 'calc(env(safe-area-inset-bottom, 0px) + 24px)',
        }}
      >
        {children}
      </div>
    </div>
  )
}

type Variant = 'primary' | 'light' | 'surface' | 'outline'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-pl-brand text-white',
  light: 'bg-white text-black',
  surface: 'bg-pl-surface2 text-pl-tx border border-pl-line2',
  outline: 'bg-transparent text-pl-tx border border-pl-line2',
}

export function PLButton({
  variant = 'primary',
  fullWidth = true,
  loading = false,
  className,
  children,
  disabled,
  ...rest
}: {
  variant?: Variant
  fullWidth?: boolean
  loading?: boolean
} & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center gap-2.5 rounded-pl px-4 py-[14px] font-bold',
        'text-[15px] leading-none transition active:scale-[.985] disabled:opacity-50 disabled:active:scale-100',
        fullWidth && 'w-full',
        VARIANTS[variant],
        className,
      )}
    >
      {loading ? <Spinner /> : children}
    </button>
  )
}

export function BackButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      aria-label="Назад"
      className="mb-6 -ml-1 flex h-9 w-9 items-center justify-center text-pl-mut active:text-pl-tx"
    >
      <BackIcon size={22} />
    </button>
  )
}

function Spinner() {
  return (
    <span className="inline-block h-[18px] w-[18px] animate-spin rounded-full border-2 border-white/30 border-t-white" />
  )
}
