import type { CSSProperties } from 'react'
import { cn } from '@/lib/utils'

type BadgeVariant =
  | 'accent'
  | 'purple'
  | 'muted'
  | 'statusDraft'
  | 'statusRegistration'
  | 'statusActive'
  | 'statusCompleted'
  | 'statusCancelled'

interface BadgeProps {
  children: React.ReactNode
  className?: string
  variant?: BadgeVariant
}

const STATUS_CSS_VAR: Record<Exclude<BadgeVariant, 'accent' | 'purple' | 'muted'>, string> = {
  statusDraft: '--status-draft-rgb',
  statusRegistration: '--status-registration-rgb',
  statusActive: '--status-active-rgb',
  statusCompleted: '--status-completed-rgb',
  statusCancelled: '--status-cancelled-rgb',
}

export function Badge({ children, className, variant = 'accent' }: BadgeProps) {
  const isStatusVariant = variant in STATUS_CSS_VAR
  const statusStyle = isStatusVariant
    ? {
      color: `rgb(var(${STATUS_CSS_VAR[variant as keyof typeof STATUS_CSS_VAR]}))`,
      backgroundColor: `rgb(var(${STATUS_CSS_VAR[variant as keyof typeof STATUS_CSS_VAR]}) / 0.16)`,
      borderColor: `rgb(var(${STATUS_CSS_VAR[variant as keyof typeof STATUS_CSS_VAR]}) / 0.34)`,
    } satisfies CSSProperties
    : undefined

  return (
    <span
      className={cn(
        'inline-block text-[10px] font-bold px-2 py-0.5 rounded-full border',
        {
          'bg-tg-accent/15 text-tg-accent border-tg-accent/35': variant === 'accent',
          'bg-tg-accent2/15 text-tg-accent2 border-tg-accent2/35': variant === 'purple',
          'bg-tg-muted/15 text-tg-muted border-tg-muted/35': variant === 'muted',
        },
        className,
      )}
      style={statusStyle}
    >
      {children}
    </span>
  )
}
