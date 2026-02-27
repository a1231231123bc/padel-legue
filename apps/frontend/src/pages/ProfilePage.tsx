import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Bell, Check, ChevronRight, CircleHelp, Info, Pencil, PencilLine, Shield } from 'lucide-react'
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
  const { mutate: updateName, isPending: isUpdatingName } = useMutation({
    mutationFn: (data: { first_name: string; last_name?: string | null }) => usersApi.updateMe(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['me'] })
      setIsEditingName(false)
    },
  })
  const [isEditingName, setIsEditingName] = useState(false)
  const [editNameValue, setEditNameValue] = useState('')

  if (isLoading) return <PageSpinner />

  const firstName = user?.first_name || tgUser?.first_name || '?'
  const lastName = user?.last_name || tgUser?.last_name
  const photoUrl = user?.photo_url || tgUser?.photo_url
  const username = user?.username || tgUser?.username
  const displayName = [firstName, lastName].filter(Boolean).join(' ').trim() || '—'
  const isAdmin = user?.role === 'admin' || user?.role === 'superadmin'
  const isOrganizerVerified = user?.role === 'organizer' && user.organizer_approved
  const showWins = (user?.wins_count ?? 0) > 0
  const statItems = [
    {
      key: 'level',
      node: (
        <LevelStatItem
          value={user?.level ?? '-'}
          levels={LEVELS}
          disabled={isUpdatingLevel}
          onSelect={(level) => updateLevel(level)}
        />
      ),
    },
    {
      key: 'games',
      node: <StatItem value={user?.games_count ?? 0} label="Турниры" />,
    },
    ...(showWins
      ? [{
          key: 'wins',
          node: <StatItem value={user?.wins_count ?? 0} label="Победы" />,
        }]
      : []),
  ]
  const menuItems = isAdmin
    ? [{ icon: 'shield', label: 'Админка', to: '/admin/access' } as MenuItem, ...BASE_MENU_ITEMS]
    : BASE_MENU_ITEMS

  return (
    <div className="flex flex-col pb-6">
      {/* Profile header */}
      <div className="px-4 pt-6 pb-3 flex flex-col items-center">
        <Avatar
          firstName={firstName}
          lastName={lastName}
          photoUrl={photoUrl}
          size="lg"
          className="mb-3"
        />
        <div className="flex items-center gap-2">
          {isEditingName ? (
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={editNameValue}
                onChange={(e) => setEditNameValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    const parts = editNameValue.trim().split(/\s+/)
                    const newFirst = parts[0] || firstName
                    const newLast = parts.slice(1).join(' ').trim()
                    if (newFirst) updateName({ first_name: newFirst, last_name: newLast || null })
                  }
                  if (e.key === 'Escape') setIsEditingName(false)
                }}
                onBlur={() => {
                  const parts = editNameValue.trim().split(/\s+/)
                  const newFirst = parts[0] || firstName
                  const newLast = parts.slice(1).join(' ').trim()
                  if (newFirst && (newFirst !== firstName || newLast !== (lastName ?? ''))) {
                    updateName({ first_name: newFirst, last_name: newLast || null })
                  } else {
                    setIsEditingName(false)
                  }
                }}
                autoFocus
                disabled={isUpdatingName}
                className="bg-tg-card border border-tg-border rounded-tg-sm px-2 py-1 text-tg-text font-extrabold text-xl min-w-[120px] outline-none focus:border-tg-accent/50"
                placeholder="Имя"
              />
            </div>
          ) : (
            <>
              <p className="text-tg-text font-extrabold text-xl">{displayName}</p>
              <button
                type="button"
                onClick={() => {
                  setEditNameValue(displayName)
                  setIsEditingName(true)
                }}
                className="p-1 rounded-full text-tg-muted hover:text-tg-text active:opacity-70 transition-colors"
                aria-label="Редактировать имя"
              >
                <Pencil className="w-4 h-4" strokeWidth={2} />
              </button>
            </>
          )}
          {!isEditingName && isOrganizerVerified && (
            <span className="inline-flex items-center justify-center w-5 h-5 rounded-full bg-tg-accent text-tg-btn-text">
              <Check className="w-3 h-3" strokeWidth={3} />
            </span>
          )}
        </div>
        {username && (
          <p className="text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))] text-sm mt-0.5">@{username}</p>
        )}
      </div>

      {/* Stats */}
      <div className="mx-4 mt-2 mb-4 rounded-tg p-px bg-[linear-gradient(135deg,var(--brand-accent-primary),var(--brand-accent-secondary))]">
        <div className="bg-tg-bg rounded-[15px] p-4 flex items-center">
          {statItems.map((item, index) => (
            <div key={item.key} className="contents">
              <div className="flex-1">{item.node}</div>
              {index < statItems.length - 1 && <div className="w-px h-8 bg-[rgba(142,142,147,0.3)]" />}
            </div>
          ))}
        </div>
      </div>

      {/* Menu */}
      <div className="mx-4 bg-[rgba(255,255,255,0.01)] border border-[rgba(142,142,147,0.3)] rounded-tg overflow-hidden mb-4">
        {menuItems.map((item, i) => {
          const isLast = i === menuItems.length - 1
          const inner = (
            <div className="flex items-center gap-3 px-4 py-3.5">
              <span className="text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))] w-6 h-6 flex items-center justify-center">
                <MenuIcon type={item.icon} />
              </span>
              <span className="flex-1 text-tg-text text-sm font-semibold">{item.label}</span>
              {item.to === '/notifications' && (unread?.count ?? 0) > 0 && (
                <span className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full bg-tg-accent text-tg-btn-text text-[11px] leading-none font-extrabold text-center">
                  {unread?.count}
                </span>
              )}
              <span className="text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))]">
                <ChevronRightIcon />
              </span>
            </div>
          )

          if (item.to) {
            return (
              <div key={item.label}>
                <button onClick={() => navigate(item.to!)} className="w-full text-left active:opacity-70">
                  {inner}
                </button>
                {!isLast && <div className="ml-[52px] mr-4 border-t border-[rgba(142,142,147,0.3)]" />}
              </div>
            )
          }
          return (
            <div key={item.label}>
              <a href={item.href} target="_blank" rel="noreferrer" className="block active:opacity-70">
                {inner}
              </a>
              {!isLast && <div className="ml-[52px] mr-4 border-t border-[rgba(142,142,147,0.3)]" />}
            </div>
          )
        })}
      </div>

      {/* Version */}
      <p className="text-center ui-text-secondary opacity-50">PadelBook v{APP_VERSION}</p>
    </div>
  )
}

function StatItem({ value, label }: { value: string | number; label: string }) {
  return (
    <div className="flex flex-col items-center gap-0.5">
      <span className="text-[color:var(--tg-theme-text-color,#ffffff)] font-extrabold text-[24px] leading-none">{value}</span>
      <span className="text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))] text-xs font-semibold">{label}</span>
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
    <label className="flex flex-col items-center gap-0.5 cursor-pointer">
      <select
        value={value}
        onChange={(e) => onSelect(e.target.value as 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+')}
        disabled={disabled}
        className="appearance-none bg-transparent text-tg-accent font-extrabold text-[24px] leading-none text-center outline-none disabled:opacity-60 cursor-pointer"
      >
        <option value="-" disabled>-</option>
        {levels.map((level) => (
          <option key={level} value={level} className="text-black">
            {level}
          </option>
        ))}
      </select>
      <span className="text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))] text-xs font-semibold inline-flex items-center gap-1">
        Уровень
        <PencilLine className="w-3 h-3" strokeWidth={2} />
      </span>
    </label>
  )
}

function ChevronRightIcon() {
  return <ChevronRight className="w-5 h-5" strokeWidth={2.25} />
}

function MenuIcon({ type }: { type: MenuItem['icon'] }) {
  if (type === 'bell') {
    return <Bell className="w-4 h-4" strokeWidth={2} />
  }
  if (type === 'info') {
    return <Info className="w-4 h-4" strokeWidth={2} />
  }
  if (type === 'shield') {
    return <Shield className="w-4 h-4" strokeWidth={2} />
  }
  return <CircleHelp className="w-4 h-4" strokeWidth={2} />
}
