import { NavLink } from 'react-router-dom'
import { clsx } from 'clsx'

const navItems = [
  { to: '/home', icon: 'home' as const, label: 'Главная' },
  { to: '/tournaments', icon: 'trophy' as const, label: 'Турниры' },
  { to: '/profile', icon: 'user' as const, label: 'Профиль' },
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
                <NavIcon type={item.icon} active={isActive} />
              </span>
              {item.label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  )
}

function NavIcon({ type, active }: { type: 'home' | 'trophy' | 'user'; active: boolean }) {
  const fill = active ? 'currentColor' : 'none'
  const stroke = 'currentColor'

  if (type === 'home') {
    return (
      <svg viewBox="0 0 24 24" className="w-6 h-6" fill={fill} stroke={stroke} strokeWidth="2">
        <path d="M3 11.5 12 4l9 7.5" />
        <path d="M5 10.5V20h14v-9.5" />
      </svg>
    )
  }

  if (type === 'trophy') {
    return (
      <svg viewBox="0 0 24 24" className="w-6 h-6" fill={fill} stroke={stroke} strokeWidth="2">
        <path d="M8 4h8v3a4 4 0 0 1-8 0z" />
        <path d="M7 5H4a3 3 0 0 0 3 3" />
        <path d="M17 5h3a3 3 0 0 1-3 3" />
        <path d="M12 11v4" />
        <path d="M9 19h6" />
      </svg>
    )
  }

  return (
    <svg viewBox="0 0 24 24" className="w-6 h-6" fill={fill} stroke={stroke} strokeWidth="2">
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20a7 7 0 0 1 14 0" />
    </svg>
  )
}
