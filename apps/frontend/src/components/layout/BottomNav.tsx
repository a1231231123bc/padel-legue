import { NavLink } from 'react-router-dom'
import { clsx } from 'clsx'

const navItems = [
  { to: '/home', icon: '🏠', label: 'Главная' },
  { to: '/courts', icon: '🎾', label: 'Корты' },
  { to: '/tournaments', icon: '🏆', label: 'Турниры' },
  { to: '/bookings', icon: '📋', label: 'Брони' },
  { to: '/profile', icon: '👤', label: 'Профиль' },
]

export function BottomNav() {
  return (
    <nav className="fixed bottom-0 left-1/2 -translate-x-1/2 w-full max-w-md bg-tg-secondary border-t border-tg-border flex z-50">
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          className={({ isActive }) =>
            clsx(
              'flex-1 flex flex-col items-center gap-1 py-2.5 pb-4 text-[9px] font-semibold tracking-wide',
              isActive ? 'text-tg-accent' : 'text-tg-muted',
            )
          }
        >
          <span className="text-xl">{item.icon}</span>
          {item.label}
        </NavLink>
      ))}
    </nav>
  )
}
