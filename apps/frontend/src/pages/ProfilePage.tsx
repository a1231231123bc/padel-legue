import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { notificationsApi, usersApi } from '@/lib/api'
import { APP_VERSION } from '@/lib/changelog'
import { getTgUser } from '@/lib/telegram'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'

const BASE_MENU_ITEMS = [
  { icon: '🔔', label: 'Уведомления', to: '/notifications' },
  { icon: '🧾', label: 'О приложении', to: '/about' },
  { icon: '❓', label: 'Помощь', href: 'https://t.me/PadelBooking66_bot' },
]

export function ProfilePage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const tgUser = getTgUser()
  const LEVELS: Array<'-D' | '-C' | '-B' | '-A' | 'D' | 'C' | 'B'> = ['-D', '-C', '-B', '-A', 'D', 'C', 'B']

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
    mutationFn: (level: '-D' | '-C' | '-B' | '-A' | 'D' | 'C' | 'B') => usersApi.updateMe({ level }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  })

  if (isLoading) return <PageSpinner />

  const winRate = user && user.games_count > 0
    ? Math.round((user.wins_count / user.games_count) * 100)
    : 0

  const firstName = user?.first_name || tgUser?.first_name || '?'
  const lastName = user?.last_name || tgUser?.last_name
  const photoUrl = user?.photo_url || tgUser?.photo_url
  const username = user?.username || tgUser?.username
  const displayName = [firstName, lastName].filter(Boolean).join(' ').trim() || '—'
  const isAdmin = user?.role === 'admin' || user?.role === 'superadmin'
  const menuItems = isAdmin
    ? [{ icon: '🛡️', label: 'Админка', to: '/admin/access' }, ...BASE_MENU_ITEMS]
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
        <p className="text-tg-text font-extrabold text-xl">
          {displayName}
        </p>
        {username && (
          <p className="text-tg-muted text-sm mt-0.5">@{username}</p>
        )}
      </div>

      {/* Stats */}
      <div className="mx-4 bg-tg-card rounded-tg p-4 flex items-center justify-around mb-6">
        <StatItem value={user?.games_count ?? 0} label="Игр" />
        <div className="w-px h-10 bg-tg-border" />
        <StatItem value={user?.wins_count ?? 0} label="Побед" />
        <div className="w-px h-10 bg-tg-border" />
        <StatItem value={`${winRate}%`} label="Винрейт" />
        <div className="w-px h-10 bg-tg-border" />
        <StatItem value={user?.rating.toFixed(1) ?? '—'} label="Рейтинг" />
      </div>

      <div className="mx-4 bg-tg-card rounded-tg-sm px-4 py-3 mb-4">
        <p className="text-tg-muted text-xs uppercase tracking-wide mb-1">Статус организатора</p>
        {user?.role === 'organizer' ? (
          <p className={`text-sm font-bold ${user.organizer_approved ? 'text-tg-accent' : 'text-yellow-400'}`}>
            {user.organizer_approved ? '✅ Аппрувнут' : '🕐 На модерации'}
          </p>
        ) : user?.role === 'admin' || user?.role === 'superadmin' ? (
          <p className="text-sm font-bold text-tg-accent">🛡️ Админ-доступ</p>
        ) : (
          <p className="text-sm font-bold text-tg-muted">👤 Игрок</p>
        )}
      </div>

      <div className="mx-4 bg-tg-card rounded-tg-sm px-4 py-3 mb-4">
        <p className="text-tg-muted text-xs uppercase tracking-wide mb-2">Уровень игрока</p>
        <div className="flex flex-wrap gap-2">
          {LEVELS.map((lvl) => (
            <button
              key={lvl}
              onClick={() => updateLevel(lvl)}
              disabled={isUpdatingLevel}
              className={`px-3 py-1.5 rounded-full text-xs font-bold border transition-colors ${
                user?.level === lvl
                  ? 'bg-tg-accent text-tg-btn-text border-tg-accent'
                  : 'bg-tg-secondary text-tg-muted border-tg-border'
              } ${isUpdatingLevel ? 'opacity-60' : 'active:opacity-70'}`}
            >
              {lvl}
            </button>
          ))}
        </div>
      </div>

      {/* Menu */}
      <div className="mx-4 bg-tg-card rounded-tg overflow-hidden mb-4">
        {menuItems.map((item, i) => {
          const isLast = i === menuItems.length - 1
          const inner = (
            <div className={`flex items-center gap-3 px-4 py-3.5 ${!isLast ? 'border-b border-tg-border' : ''}`}>
              <span className="text-xl w-6 text-center">{item.icon}</span>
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

function StatItem({ value, label }: { value: string | number; label: string }) {
  return (
    <div className="flex flex-col items-center gap-0.5">
      <span className="text-tg-accent font-extrabold text-xl">{value}</span>
      <span className="text-tg-muted text-xs">{label}</span>
    </div>
  )
}
