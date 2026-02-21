import { cn } from '@/lib/utils'

interface BadgeProps {
  children: React.ReactNode
  className?: string
  variant?: 'accent' | 'purple' | 'muted'
}

export function Badge({ children, className, variant = 'accent' }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-block text-[10px] font-bold px-2 py-0.5 rounded-full',
        {
          'bg-tg-accent/15 text-tg-accent': variant === 'accent',
          'bg-tg-accent2/15 text-tg-accent2': variant === 'purple',
          'bg-tg-muted/15 text-tg-muted': variant === 'muted',
        },
        className,
      )}
    >
      {children}
    </span>
  )
}
