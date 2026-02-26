import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { clsx } from 'clsx'
import type { LucideIcon } from 'lucide-react'
import { House, Trophy, UserRound } from 'lucide-react'

const navItems = [
  { to: '/home', icon: House, label: 'Главная' },
  { to: '/tournaments', icon: Trophy, label: 'Турниры' },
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
      style={{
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
              'flex-1 flex flex-col items-center gap-1 py-2.5 pb-4 text-[11px] font-medium tracking-wide transition-colors',
              isActive ? 'text-tg-accent' : 'text-slate-400',
            )
          }
        >
          {({ isActive }) => (
            <>
              <span className="w-6 h-6 flex items-center justify-center">
                <NavIcon Icon={item.icon} active={isActive} path={item.to} />
              </span>
              {item.label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

function SolidTrophyIcon() {
  return (
    <svg viewBox="0 0 24 24" className="w-6 h-6 fill-current" aria-hidden>
      <path d="M7 3h10v2h3v3c0 2.79-2.02 5.1-4.67 5.56A5.01 5.01 0 0 1 13 17v2h4v2H7v-2h4v-2a5.01 5.01 0 0 1-2.33-3.44C6.02 13.1 4 10.79 4 8V5h3V3Zm10 2v3a3 3 0 0 1-1.78 2.74A5.02 5.02 0 0 0 16 8V5h1Zm-9 0H7v3c0 1.11.6 2.08 1.49 2.6A5.02 5.02 0 0 1 8 8V5Z" />
    </svg>
  )
}

function NavIcon({ Icon, active, path }: { Icon: LucideIcon; active: boolean; path: string }) {
  if (active && path === '/tournaments') {
    return <SolidTrophyIcon />
  }

  return (
    <Icon
      className={clsx('w-6 h-6', active && 'fill-current')}
      strokeWidth={2.1}
      aria-hidden
    />
  )
}
