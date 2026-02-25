import { NavLink } from 'react-router-dom'
import { clsx } from 'clsx'
import type { LucideIcon } from 'lucide-react'
import { House, Trophy, UserRound } from 'lucide-react'

const navItems = [
  { to: '/home', icon: House, label: 'Главная' },
  { to: '/tournaments', icon: Trophy, label: 'Турниры' },
  { to: '/profile', icon: UserRound, label: 'Профиль' },
]

export function BottomNav() {
  return (
    <nav className="fixed bottom-0 left-1/2 -translate-x-1/2 w-full max-w-md bg-[rgba(28,28,46,0.72)] backdrop-blur-md border-t border-white/15 flex z-50">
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
      className={clsx('w-6 h-6', active && 'fill-current')}
      strokeWidth={2.1}
      aria-hidden
    />
  )
}
