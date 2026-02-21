import { cn } from '@/lib/utils'
import { type ButtonHTMLAttributes, forwardRef } from 'react'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'outline' | 'ghost'
  size?: 'sm' | 'md' | 'lg'
  fullWidth?: boolean
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = 'primary', size = 'md', fullWidth, className, children, ...props }, ref) => {
    return (
      <button
        ref={ref}
        className={cn(
          'inline-flex items-center justify-center gap-1.5 font-bold rounded-3xl border-none cursor-pointer transition-opacity active:opacity-70',
          {
            'bg-tg-accent text-tg-btn-text': variant === 'primary',
            'bg-transparent border border-tg-accent text-tg-accent': variant === 'outline',
            'bg-white/5 text-tg-text': variant === 'ghost',
          },
          {
            'text-xs px-3 py-1.5': size === 'sm',
            'text-sm px-4 py-2': size === 'md',
            'text-[15px] px-5 py-3 font-extrabold': size === 'lg',
          },
          fullWidth && 'w-full justify-center',
          className,
        )}
        {...props}
      >
        {children}
      </button>
    )
  },
)
Button.displayName = 'Button'
