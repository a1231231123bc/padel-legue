import { cn } from '@/lib/utils'
import { initials } from '@/lib/utils'

/** Muted "expensive" shades — work in both light and dark Telegram themes */
const TEXT_AVATAR_COLORS = [
  'bg-[#1e3a5f]',      // dark blue / navy
  'bg-[#065f46]',      // dark emerald
  'bg-[#4c1d95]',      // deep purple
  'bg-[#134e4a]',      // teal
  'bg-[#312e81]',      // indigo
  'bg-[#7f1d1d]',      // burgundy
  'bg-[#78350f]',      // umber
  'bg-[#0f172a]',      // slate
] as const

function colorIndexFromChar(char: string): number {
  const code = char.charCodeAt(0) ?? 0
  return code % TEXT_AVATAR_COLORS.length
}

interface AvatarProps {
  firstName: string
  lastName?: string | null
  photoUrl?: string | null
  size?: 'sm' | 'md' | 'lg'
  className?: string
  /** Force text-only avatar (no photo); color derived from first char of initials */
  textOnly?: boolean
}

export function Avatar({ firstName, lastName, photoUrl, size = 'md', className, textOnly = false }: AvatarProps) {
  const sizeClass = {
    sm: 'w-6 h-6 text-[10px]',
    md: 'w-9 h-9 text-sm',
    lg: 'w-16 h-16 text-2xl',
  }[size]

  const init = initials(firstName, lastName)
  const showText = textOnly || !photoUrl
  const bgClass = textOnly
    ? TEXT_AVATAR_COLORS[colorIndexFromChar(init[0] || '?')]
    : 'bg-gradient-to-br from-tg-accent2 to-tg-accent'

  if (!showText && photoUrl) {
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
        'rounded-full flex items-center justify-center font-extrabold text-white flex-shrink-0',
        bgClass,
        sizeClass,
        className,
      )}
    >
      {init}
    </div>
  )
}
