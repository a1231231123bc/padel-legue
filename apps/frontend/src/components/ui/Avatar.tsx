import { cn } from '@/lib/utils'
import { initials } from '@/lib/utils'

interface AvatarProps {
  firstName: string
  lastName?: string | null
  photoUrl?: string | null
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

export function Avatar({ firstName, lastName, photoUrl, size = 'md', className }: AvatarProps) {
  const sizeClass = {
    sm: 'w-6 h-6 text-[10px]',
    md: 'w-9 h-9 text-sm',
    lg: 'w-16 h-16 text-2xl',
  }[size]

  if (photoUrl) {
    return (
      <img
        src={photoUrl}
        alt={firstName}
        className={cn('rounded-full object-cover flex-shrink-0', sizeClass, className)}
      />
    )
  }

  return (
    <div
      className={cn(
        'rounded-full bg-gradient-to-br from-tg-accent2 to-tg-accent flex items-center justify-center font-extrabold text-white flex-shrink-0',
        sizeClass,
        className,
      )}
    >
      {initials(firstName, lastName)}
    </div>
  )
}
