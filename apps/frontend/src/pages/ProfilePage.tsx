import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { notificationsApi, usersApi } from '@/lib/api'
import { APP_VERSION } from '@/lib/changelog'
import { getTgUser } from '@/lib/telegram'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'

type MenuItem = {
  icon: 'bell' | 'info' | 'support' | 'shield'
  label: string
  to?: string
  href?: string
}

const BASE_MENU_ITEMS: MenuItem[] = [
  { icon: 'bell', label: 'Уведомления', to: '/notifications' },
  { icon: 'info', label: 'О приложении', to: '/about' },
  { icon: 'support', label: 'Поддержка', href: 'https://t.me/PadelBooking66_bot' },
]

export function ProfilePage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const tgUser = getTgUser()
  const LEVELS: Array<'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'> = ['D-', 'D', 'D+', 'C-', 'C', 'C+']

  const { data: user, isLoading } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })
  const { data: unread } = useQuery({
    queryKey: ['notifications', 'unread-count'],
    queryFn: notificationsApi.unreadCount,
    staleTime: 15_000,
  })
  const { mutate: updateLevel, isPending: isUpdatingLevel } = useMutation({
    mutationFn: (level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+') => usersApi.updateMe({ level }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  })

  if (isLoading) return <PageSpinner />

  const firstName = user?.first_name || tgUser?.first_name || '?'
  const lastName = user?.last_name || tgUser?.last_name
  const photoUrl = user?.photo_url || tgUser?.photo_url
  const username = user?.username || tgUser?.username
  const displayName = [firstName, lastName].filter(Boolean).join(' ').trim() || '—'
  const isAdmin = user?.role === 'admin' || user?.role === 'superadmin'
  const isOrganizerVerified = user?.role === 'organizer' && user.organizer_approved
  const menuItems = isAdmin
    ? [{ icon: 'shield', label: 'Админка', to: '/admin/access' } as MenuItem, ...BASE_MENU_ITEMS]
    : BASE_MENU_ITEMS

  return (
    <div className="flex flex-col pb-6">
      {/* Profile header */}
      <div className="px-4 pt-6 pb-5 flex flex-col items-center">
        <Avatar
          firstName={firstName}
          lastName={lastName}
          photoUrl={photoUrl}
          size="lg"
          className="mb-3"
        />
        <div className="flex items-center gap-2">
          <p className="text-tg-text font-extrabold text-xl">{displayName}</p>
          {isOrganizerVerified && (
            <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-tg-accent text-tg-btn-text text-[11px] font-extrabold">
              ✓
            </span>
          )}
        </div>
        {username && (
          <p className="text-tg-muted text-sm mt-0.5">@{username}</p>
        )}
      </div>

      {/* Stats */}
      <div className="mx-4 bg-tg-card rounded-tg p-4 flex items-center justify-around mb-6">
        <LevelStatItem
          value={user?.level ?? '-'}
          levels={LEVELS}
          disabled={isUpdatingLevel}
          onSelect={(level) => updateLevel(level)}
        />
        <div className="w-px h-10 bg-tg-border" />
        <StatItem value={user?.games_count ?? 0} label="Матчи" positive={false} />
        <div className="w-px h-10 bg-tg-border" />
        <StatItem value={user?.wins_count ?? 0} label="Победы" positive={(user?.wins_count ?? 0) > 0} />
      </div>

      {/* Menu */}
      <div className="mx-4 bg-tg-card rounded-tg overflow-hidden mb-4">
        {menuItems.map((item, i) => {
          const isLast = i === menuItems.length - 1
          const inner = (
            <div className={`flex items-center gap-3 px-4 py-3.5 ${!isLast ? 'border-b border-tg-border' : ''}`}>
              <span className="text-slate-300 w-6 h-6 flex items-center justify-center">
                <MenuIcon type={item.icon} />
              </span>
              <span className="flex-1 text-tg-text text-sm font-semibold">{item.label}</span>
              {item.to === '/notifications' && (unread?.count ?? 0) > 0 && (
                <span className="bg-tg-accent text-tg-btn-text text-[10px] leading-none px-1.5 py-1 rounded-full font-bold">
                  {unread?.count}
                </span>
              )}
              <span className="text-tg-muted text-xs">→</span>
            </div>
          )

          if (item.to) {
            return (
              <button key={item.label} onClick={() => navigate(item.to!)} className="w-full text-left active:opacity-70">
                {inner}
              </button>
            )
          }
          return (
            <a key={item.label} href={item.href} target="_blank" rel="noreferrer" className="block active:opacity-70">
              {inner}
            </a>
          )
        })}
      </div>

      {/* Version */}
      <p className="text-center text-tg-muted text-xs opacity-50">PadelBook v{APP_VERSION}</p>
    </div>
  )
}

function StatItem({ value, label, positive }: { value: string | number; label: string; positive: boolean }) {
  const asNumber = typeof value === 'number' ? value : Number.NaN
  const isPositiveNumber = !Number.isNaN(asNumber) && asNumber > 0
  const color = positive || isPositiveNumber ? 'text-tg-accent' : 'text-white'
  return (
    <div className="flex flex-col items-center gap-0.5">
      <span className={`${color} font-extrabold text-xl`}>{value}</span>
      <span className="text-tg-muted text-xs">{label}</span>
    </div>
  )
}

function LevelStatItem({
  value,
  levels,
  disabled,
  onSelect,
}: {
  value: string
  levels: Array<'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'>
  disabled: boolean
  onSelect: (level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+') => void
}) {
  return (
    <div className="flex flex-col items-center gap-0.5">
      <select
        value={value}
        onChange={(e) => onSelect(e.target.value as 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+')}
        disabled={disabled}
        className="bg-transparent text-tg-accent font-extrabold text-xl text-center outline-none disabled:opacity-60"
      >
        <option value="-" disabled>-</option>
        {levels.map((level) => (
          <option key={level} value={level} className="text-black">
            {level}
          </option>
        ))}
      </select>
      <span className="text-tg-muted text-xs">Уровень</span>
    </div>
  )
}

function MenuIcon({ type }: { type: MenuItem['icon'] }) {
  if (type === 'bell') {
    return (
      <svg viewBox="0 0 24 24" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M6 8a6 6 0 1 1 12 0v5l2 3H4l2-3z" />
        <path d="M10 19a2 2 0 0 0 4 0" />
      </svg>
    )
  }
  if (type === 'info') {
    return (
      <svg viewBox="0 0 24 24" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="9" />
        <path d="M12 10v6" />
        <path d="M12 7h.01" />
      </svg>
    )
  }
  if (type === 'shield') {
    return (
      <svg viewBox="0 0 24 24" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 24 24" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z" />
      <path d="M8 9h8M8 13h5" />
    </svg>
  )
}
