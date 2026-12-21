import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { clsx } from 'clsx'
import type { LucideIcon } from 'lucide-react'
import { ChartNoAxesColumn, House, Trophy, UserRound } from 'lucide-react'
import { BLOOM, isBloom } from '@/lib/theme'
import { Lotus } from '@/components/bloom/Ornaments'

const navItems = [
  { to: '/home', icon: House, label: 'Главная' },
  { to: '/tournaments', icon: Trophy, label: 'Турниры' },
  { to: '/rating', icon: ChartNoAxesColumn, label: 'Рейтинг' },
  { to: '/profile', icon: UserRound, label: 'Профиль' },
]

function withAlpha(color: string, alpha: number): string {
  const value = color.trim()

  if (value.startsWith('#')) {
    const hex = value.slice(1)
    const normalized = hex.length === 3
      ? hex.split('').map((ch) => ch + ch).join('')
      : hex
    if (normalized.length === 6) {
      const r = parseInt(normalized.slice(0, 2), 16)
      const g = parseInt(normalized.slice(2, 4), 16)
      const b = parseInt(normalized.slice(4, 6), 16)
      return `rgba(${r}, ${g}, ${b}, ${alpha})`
    }
  }

  if (value.startsWith('rgb(')) {
    const inner = value.slice(4, -1)
    return `rgba(${inner}, ${alpha})`
  }

  if (value.startsWith('rgba(')) {
    const inner = value.slice(5, -1).split(',').slice(0, 3).join(',')
    return `rgba(${inner}, ${alpha})`
  }

  return `rgba(0, 0, 0, ${alpha})`
}

export function BottomNav() {
  const [bgColor, setBgColor] = useState('rgba(26, 29, 36, 0.78)')

  useEffect(() => {
    const styles = getComputedStyle(document.documentElement)
    const tgSecondary = styles.getPropertyValue('--tg-theme-secondary-bg-color').trim()
      || styles.getPropertyValue('--tg-secondary').trim()
      || '#1a1d24'
    setBgColor(withAlpha(tgSecondary, 0.78))
  }, [])

  return (
    <nav
      className="fixed bottom-0 left-1/2 -translate-x-1/2 w-full max-w-md backdrop-blur-md border-t flex z-50"
      style={isBloom
        ? { backgroundColor: BLOOM.deep, borderColor: BLOOM.border }
        : {
            backgroundColor: bgColor,
            borderColor: 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
          }}
    >
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          className={({ isActive }) =>
            clsx(
              'relative flex-1 flex flex-col items-center gap-1 py-2.5 pb-4 text-[11px] font-medium tracking-wide transition-colors',
              isActive ? 'text-tg-accent' : isBloom ? 'text-[#BC9EA4] font-semibold' : 'text-slate-400',
            )
          }
        >
          {({ isActive }) => (
            <>
              {isBloom && isActive && (
                <span className="absolute -top-[9px] left-1/2 -translate-x-1/2">
                  <Lotus width={16} />
                </span>
              )}
              <span className="w-6 h-6 flex items-center justify-center">
                <NavIcon Icon={item.icon} active={isActive} />
              </span>
              {item.label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

function NavIcon({ Icon, active }: { Icon: LucideIcon; active: boolean }) {
  return (
    <Icon
      className={clsx('w-6 h-6', active && !isBloom && 'fill-current')}
      strokeWidth={isBloom ? 1.7 : 2.1}
      aria-hidden
    />
  )
}
