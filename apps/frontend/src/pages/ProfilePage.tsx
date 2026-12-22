import { useNavigate } from 'react-router-dom'
import { createPortal } from 'react-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Bell, Check, ChevronRight, CircleHelp, Info, MessageCircle, Pencil, PencilLine, ScrollText, Shield, Trash2, Wallet, X } from 'lucide-react'
import { notificationsApi, paymentsApiClient, usersApi } from '@/lib/api'
import { APP_VERSION } from '@/lib/changelog'
import { getTgUser, TELEGRAM_BOT_USERNAME } from '@/lib/telegram'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { BRAND_NAME, isBloom } from '@/lib/theme'
import { BloomCard, LeafSprig, LotusDivider } from '@/components/bloom/Ornaments'
import { GenderPicker } from '@/components/bloom/MixedRegistration'
import { tr } from '@/i18n'
import { useRules } from '@/components/bloom/RulesConsent'
import { LanguageSwitcher } from '@/components/LanguageSwitcher'

type MenuItem = {
  icon: 'bell' | 'info' | 'support' | 'shield' | 'trash' | 'rules'
  label: string
  to?: string
  href?: string
  action?: () => void
}

const ADMIN_MENU_ITEMS: MenuItem[] = [
  { icon: 'bell', label: 'Уведомления', to: '/notifications' },
  // Only the version and PadelBook's changelog, so Bloom doesn't show it.
  ...(isBloom ? [] : [{ icon: 'info', label: 'О приложении', to: '/about' } as MenuItem]),
]
const BASE_MENU_ITEMS: MenuItem[] = [
  { icon: 'support', label: 'Поддержка', href: `https://t.me/${TELEGRAM_BOT_USERNAME}` },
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
    enabled: !!user && (user.role === 'admin' || user.role === 'superadmin'),
  })
  const rulesText = useRules()
  const { data: wallet } = useQuery({
    queryKey: ['wallet'],
    queryFn: paymentsApiClient.getWallet,
    staleTime: 30_000,
  })
  const { mutate: updateLevel, isPending: isUpdatingLevel } = useMutation({
    mutationFn: (level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+') => usersApi.updateMe({ level }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  })
  const { mutate: updateGender, isPending: isUpdatingGender } = useMutation({
    mutationFn: (gender: 'female' | 'male') => usersApi.updateMe({ gender }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  })
  const { mutate: unlinkCommunityChat, isPending: isUnlinkingChat } = useMutation({
    mutationFn: () => usersApi.updateMe({ community_chat_id: null }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['me'] }),
  })
  const { mutate: updateName, isPending: isUpdatingName } = useMutation({
    mutationFn: (data: { first_name: string; last_name?: string | null }) => usersApi.updateMe(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['me'] })
      setShowEditNameDialog(false)
    },
  })
  const [deleteError, setDeleteError] = useState('')
  const { mutate: deleteAccount, isPending: isDeleting } = useMutation({
    mutationFn: () => usersApi.deleteMe(),
    onSuccess: () => {
      localStorage.clear()
      window.location.reload()
    },
    onError: (err) => {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      setDeleteError(msg || tr('Ошибка при удалении аккаунта'))
    },
  })
  const [showEditNameDialog, setShowEditNameDialog] = useState(false)
  const [showDeleteConfirmDialog, setShowDeleteConfirmDialog] = useState(false)
  const [editNameValue, setEditNameValue] = useState('')

  if (isLoading) return <PageSpinner />

  const firstName = user?.first_name ?? tgUser?.first_name ?? '?'
  const lastName = user?.last_name ?? tgUser?.last_name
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
      key: 'rating',
      node: (
        <button type="button" className="w-full active:opacity-70" onClick={() => navigate('/rating')}>
          <StatItem value={(user?.rating ?? 0).toFixed(2)} label={`${isBloom ? tr('рейтинг') : tr('Рейтинг')}${user?.rating_level ? ` · ${user.rating_level}` : ''}`} />
        </button>
      ),
    },
    {
      key: 'games',
      node: <StatItem value={user?.games_count ?? 0} label={isBloom ? tr('матчей') : tr('Матчи')} />,
    },
    ...(showWins
      ? [{
          key: 'wins',
          node: <StatItem value={user?.wins_count ?? 0} label={isBloom ? tr('побед') : tr('Победы')} />,
        }]
      : []),
  ]
  const menuItems: MenuItem[] = [
    ...(isAdmin ? [
      { icon: 'shield', label: tr('Дашборд'), to: '/admin/dashboard' } as MenuItem,
      { icon: 'shield', label: tr('Управление'), to: '/admin/access' } as MenuItem,
      ...(isBloom ? [{ icon: 'shield', label: tr('Бухгалтерия'), to: '/accounting' } as MenuItem] : []),
    ] : []),
    ...(isAdmin ? ADMIN_MENU_ITEMS : []),
    ...(isBloom && (isAdmin || rulesText) ? [{ icon: 'rules', label: tr('Правила'), to: '/rules' } as MenuItem] : []),
    ...BASE_MENU_ITEMS,
    { icon: 'trash', label: tr('Удалить аккаунт'), action: () => setShowDeleteConfirmDialog(true) },
  ]

  return (
    <div className="flex flex-col pb-6">
      {/* Profile header */}
      <div className="px-4 pt-6 pb-3 flex flex-col items-center">
        <div className="relative">
          {isBloom && (
            <>
              <LeafSprig size={64} style={{ left: -66, top: 18, opacity: 0.55, transform: 'rotate(-35deg) scaleX(-1)' }} />
              <LeafSprig size={64} style={{ right: -66, top: 18, opacity: 0.55, transform: 'rotate(35deg)' }} />
            </>
          )}
          <Avatar
            firstName={firstName}
            lastName={lastName}
            photoUrl={photoUrl}
            size="lg"
            className={isBloom ? 'mb-3 !w-[88px] !h-[88px] !text-[30px]' : 'mb-3'}
          />
        </div>
        <div className="flex items-center gap-2">
          <p className={isBloom ? 'bloom-title !text-[26px] text-tg-text' : 'text-tg-text font-extrabold text-xl'}>{displayName}</p>
          <button
            type="button"
            onClick={() => {
              setEditNameValue(displayName)
              setShowEditNameDialog(true)
            }}
            className="p-1 rounded-full text-tg-muted hover:text-tg-text active:opacity-70 transition-colors"
            aria-label={tr('Редактировать имя')}
          >
            <Pencil className="w-4 h-4" strokeWidth={2} />
          </button>
          {isOrganizerVerified && (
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
      {isBloom ? (
        <div className="mx-4 mb-4">
          <BloomCard label="Bloom Padel Community" style={{ padding: '24px 8px 14px' }}>
            <div className="flex items-center">
              {statItems.map((item, index) => (
                <div key={item.key} className="contents">
                  <div className="flex-1">{item.node}</div>
                  {index < statItems.length - 1 && <div className="w-px h-8 bg-[#6E3A4C]" />}
                </div>
              ))}
            </div>
          </BloomCard>
        </div>
      ) : (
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
      )}

      {isBloom && user && !user.gender && (
        <div className="mx-4 mb-4">
          <BloomCard label={tr('Пол')} style={{ padding: '22px 14px 14px' }}>
            <GenderPicker value={user?.gender} onChange={(g) => updateGender(g)} disabled={isUpdatingGender} />
            <p className="text-tg-muted text-xs mt-2.5 text-center">{tr('Нужен для турниров с микс-парами')}</p>
          </BloomCard>
        </div>
      )}

      {/* Community chat for organizers */}
      {(isOrganizerVerified || isAdmin) && (
        <div className="mx-4 mb-4 bg-tg-card border border-tg-border rounded-tg p-4">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-full bg-tg-accent/15 flex items-center justify-center shrink-0">
              <MessageCircle className="h-5 w-5 text-tg-accent" strokeWidth={2} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-tg-text font-extrabold text-sm mb-1">{tr('Чат для анонсов')}</p>
              {user?.community_chat_id ? (
                <>
                  <p className="text-tg-muted text-xs mb-2">{tr('При открытии регистрации анонс уйдёт в привязанный чат.')}</p>
                  <a
                    href={(() => {
                      const id = user.community_chat_id!
                      const slug = id < 0 ? String(Math.abs(id)).replace(/^100/, '') : String(id)
                      return `https://t.me/c/${slug}`
                    })()}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-tg-accent text-xs font-semibold block mb-3 active:opacity-70"
                  >
                    {tr('Открыть чат')} →
                  </a>
                  <button
                    type="button"
                    onClick={() => unlinkCommunityChat()}
                    disabled={isUnlinkingChat}
                    className="text-red-500 text-xs font-semibold active:opacity-70"
                  >
                    {isUnlinkingChat ? tr('Отвязка...') : tr('Отвязать чат')}
                  </button>
                </>
              ) : isBloom ? (
                <p className="text-tg-muted text-xs">
                  {tr('Добавьте бота в группу. Когда откроется запись на новую игру, анонс придёт туда.')}
                </p>
              ) : (
                <p className="text-tg-muted text-xs">
                  {tr('Добавьте бота в группу вашего комьюнити и отправьте')} <code className="bg-tg-secondary px-1 rounded">/link</code> {tr('— при открытии регистрации на ваши турниры анонс будет публиковаться в этот чат.')}
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Wallet */}
      {wallet && wallet.balance > 0 && (
        <div className="mx-4 mb-4 bg-tg-card border border-tg-border rounded-tg p-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-tg-accent/15 flex items-center justify-center">
              <Wallet className="h-5 w-5 text-tg-accent" strokeWidth={2} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-tg-muted text-xs font-semibold">{tr('Баланс')}</p>
              <p className="text-tg-text font-extrabold text-lg leading-tight">{wallet.balance_display}</p>
            </div>
          </div>
        </div>
      )}

      <LanguageSwitcher className="mx-4 mb-4" />

      {/* Menu */}
      <div className={isBloom ? 'mx-4 bg-[#4C2131] border border-[#6E3A4C] rounded-[14px] overflow-hidden mb-4 px-4' : 'mx-4 bg-[rgba(255,255,255,0.01)] border border-[rgba(142,142,147,0.3)] rounded-tg overflow-hidden mb-4'}>
        {menuItems.map((item, i) => {
          const isLast = i === menuItems.length - 1
          const isDestructive = !!item.action
          const inner = (
            <div className={isBloom ? 'flex items-center gap-3.5 h-[54px]' : 'flex items-center gap-3 px-4 py-3.5'}>
              <span className={`w-6 h-6 flex items-center justify-center ${isBloom ? 'text-[#F5689B]' : isDestructive ? 'text-red-500' : 'text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))]'}`}>
                <MenuIcon type={item.icon} />
              </span>
              <span className={`flex-1 ${isBloom ? 'text-[15px] font-semibold' : 'text-sm font-semibold'} ${isBloom ? (isDestructive ? 'text-[#F5689B]' : 'text-tg-text') : isDestructive ? 'text-red-500' : 'text-tg-text'}`}>
                {tr(item.label)}
              </span>
              {item.to === '/notifications' && (unread?.count ?? 0) > 0 && (
                <span className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full bg-tg-accent text-tg-btn-text text-[11px] leading-none font-extrabold text-center">
                  {unread?.count}
                </span>
              )}
              {!item.action && (
                <span className={isBloom ? 'text-tg-text' : 'text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))]'}>
                  <ChevronRightIcon />
                </span>
              )}
            </div>
          )

          if (item.action) {
            return (
              <div key={item.label}>
                <button onClick={item.action} className="w-full text-left active:opacity-70">
                  {inner}
                </button>
                {!isLast && <div className={isBloom ? 'border-t border-[#6E3A4C]' : 'ml-[52px] mr-4 border-t border-[rgba(142,142,147,0.3)]'} />}
              </div>
            )
          }
          if (item.to) {
            return (
              <div key={item.label}>
                <button onClick={() => navigate(item.to!)} className="w-full text-left active:opacity-70">
                  {inner}
                </button>
                {!isLast && <div className={isBloom ? 'border-t border-[#6E3A4C]' : 'ml-[52px] mr-4 border-t border-[rgba(142,142,147,0.3)]'} />}
              </div>
            )
          }
          return (
            <div key={item.label}>
              <a href={item.href} target="_blank" rel="noreferrer" className="block active:opacity-70">
                {inner}
              </a>
              {!isLast && <div className={isBloom ? 'border-t border-[#6E3A4C]' : 'ml-[52px] mr-4 border-t border-[rgba(142,142,147,0.3)]'} />}
            </div>
          )
        })}
      </div>

      {/* Version (not shown on Bloom) */}
      <LotusDivider className="mb-2" />
      {!isBloom && (
        <p className="text-center ui-text-secondary opacity-50">{BRAND_NAME} v{APP_VERSION}</p>
      )}

      {showDeleteConfirmDialog && createPortal(
        <div className="fixed inset-0 z-[220] flex items-end sm:items-center justify-center p-4">
          <button
            aria-label={tr('Закрыть')}
            className="absolute inset-0 bg-black/60"
            onClick={() => !isDeleting && setShowDeleteConfirmDialog(false)}
          />
          <div className="relative w-full max-w-md bg-tg-card border border-tg-border rounded-tg p-4">
            <div className="mb-4 flex items-start justify-between gap-3">
              <p className="text-tg-text text-base font-bold">{tr('Удалить аккаунт?')}</p>
              <button
                onClick={() => !isDeleting && setShowDeleteConfirmDialog(false)}
                className="text-tg-muted active:opacity-70"
                aria-label={tr('Закрыть')}
              >
                <X className="h-4 w-4" strokeWidth={2} />
              </button>
            </div>
            <p className="text-tg-muted text-sm mb-4">
              {tr('Все ваши данные будут удалены из приложения. При следующем входе будет создан новый аккаунт.')}
            </p>
            {deleteError && (
              <p className="text-red-500 text-sm mb-3">{deleteError}</p>
            )}
            <div className="flex flex-col gap-2">
              <button
                onClick={() => deleteAccount()}
                disabled={isDeleting}
                className="w-full py-3 rounded-tg-sm bg-red-600 text-white font-bold text-base active:opacity-80 disabled:opacity-50"
              >
                {isDeleting ? tr('Удаление...') : tr('Удалить аккаунт')}
              </button>
              <button
                onClick={() => !isDeleting && setShowDeleteConfirmDialog(false)}
                className="w-full py-2.5 rounded-tg-sm border border-tg-border text-tg-muted font-medium active:opacity-70"
              >
                {tr('Отмена')}
              </button>
            </div>
          </div>
        </div>,
        document.body,
      )}

      {showEditNameDialog && createPortal(
        <div className="fixed inset-0 z-[220] flex items-end justify-center bg-black/50" onClick={() => setShowEditNameDialog(false)}>
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
            onClick={e => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
            <h3 className="text-tg-text font-extrabold text-lg mb-4">{tr('Изменить имя')}</h3>
            <input
              type="text"
              inputMode="text"
              autoComplete="name"
              autoFocus
              value={editNameValue}
              onChange={(e) => setEditNameValue(e.target.value)}
              placeholder={tr('Имя и фамилия')}
              className="w-full bg-tg-card border border-tg-border rounded-tg px-4 py-3 text-tg-text placeholder:text-tg-muted mb-4 outline-none focus:border-tg-accent/50 transition-colors"
            />
            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setShowEditNameDialog(false)}
                className="flex-1 bg-tg-card text-tg-text font-bold text-sm py-3 rounded-tg border border-tg-border active:opacity-70"
              >
                {tr('Отмена')}
              </button>
              <button
                type="button"
                onClick={() => {
                  const parts = editNameValue.trim().split(/\s+/)
                  const newFirst = parts[0] || ''
                  const newLast = parts.slice(1).join(' ').trim()
                  if (newFirst) updateName({ first_name: newFirst, last_name: newLast || null })
                }}
                disabled={!editNameValue.trim().split(/\s+/)[0] || isUpdatingName}
                className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isUpdatingName ? tr('Сохранение...') : tr('Сохранить')}
              </button>
            </div>
          </div>
        </div>,
        document.body,
      )}
    </div>
  )
}

function StatItem({ value, label }: { value: string | number; label: string }) {
  return (
    <div className="flex flex-col items-center gap-0.5">
      <span className={isBloom ? 'text-tg-text font-semibold text-[26px] leading-none' : 'text-[color:var(--tg-theme-text-color,#ffffff)] font-extrabold text-[24px] leading-none'}>{value}</span>
      <span className={isBloom ? 'text-tg-muted text-[12px] mt-1' : 'text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))] text-xs font-semibold'}>{label}</span>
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
        className={isBloom ? 'appearance-none bg-transparent text-tg-accent font-semibold text-[26px] leading-none text-center outline-none disabled:opacity-60 cursor-pointer' : 'appearance-none bg-transparent text-tg-accent font-extrabold text-[24px] leading-none text-center outline-none disabled:opacity-60 cursor-pointer'}
      >
        <option value="-" disabled>-</option>
        {levels.map((level) => (
          <option key={level} value={level} className="text-black">
            {level}
          </option>
        ))}
      </select>
      <span className={isBloom ? 'text-tg-muted text-[12px] mt-1 inline-flex items-center gap-1' : 'text-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))] text-xs font-semibold inline-flex items-center gap-1'}>
        {isBloom ? tr('уровень') : tr('Уровень')}
        <PencilLine className="w-3 h-3" strokeWidth={2} />
      </span>
    </label>
  )
}

function ChevronRightIcon() {
  return <ChevronRight className="w-5 h-5" strokeWidth={2.25} />
}

function MenuIcon({ type }: { type: MenuItem['icon'] }) {
  if (type === 'bell') return <Bell className="w-4 h-4" strokeWidth={2} />
  if (type === 'info') return <Info className="w-4 h-4" strokeWidth={2} />
  if (type === 'shield') return <Shield className="w-4 h-4" strokeWidth={2} />
  if (type === 'rules') return <ScrollText className="w-4 h-4" strokeWidth={2} />
  if (type === 'trash') return <Trash2 className="w-4 h-4" strokeWidth={2} />
  return <CircleHelp className="w-4 h-4" strokeWidth={2} />
}
