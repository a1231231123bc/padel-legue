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
          'inline-flex items-center justify-center gap-1.5 rounded-3xl border-none cursor-pointer transition-opacity active:opacity-70 ui-btn-text',
          {
            'bg-tg-accent text-tg-btn-text': variant === 'primary',
            'bg-transparent border border-tg-accent text-tg-accent': variant === 'outline',
            'bg-white/5 text-tg-text': variant === 'ghost',
          },
          {
            'px-3 py-1.5 text-[13px]': size === 'sm',
            'px-4 py-2': size === 'md',
            'px-5 py-3 text-[15px]': size === 'lg',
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
