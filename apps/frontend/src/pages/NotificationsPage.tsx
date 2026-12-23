import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { notificationsApi, tournamentsApi, type AppNotification } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { Bell, CalendarClock, CircleCheck, CircleDot, Trophy, Users, Wallet } from 'lucide-react'
import { isBloom } from '@/lib/theme'
import { LotusDivider } from '@/components/bloom/Ornaments'
import { tr } from '@/i18n'

function relativeTime(value: string): string {
  const diff = Math.max(0, Date.now() - new Date(value).getTime())
  const min = Math.floor(diff / 60_000)
  if (min < 1) return tr('сейчас')
  if (min < 60) return tr('{n} мин', { n: min })
  const h = Math.floor(min / 60)
  if (h < 24) return tr('{n} ч', { n: h })
  const d = Math.floor(h / 24)
  if (d === 1) return tr('вчера')
  return tr('{n} дн', { n: d })
}

function notificationIcon(type: string) {
  const p = { className: 'h-[18px] w-[18px]', strokeWidth: 1.8 }
  if (type.includes('pay') || type.includes('refund') || type.includes('wallet')) return <Wallet {...p} />
  if (type.includes('match') || type.includes('score')) return <CircleDot {...p} />
  if (type.includes('confirm') || type.includes('result')) return <CircleCheck {...p} />
  if (type.includes('remind') || type.includes('start')) return <CalendarClock {...p} />
  if (type.includes('participant') || type.includes('waitlist') || type.includes('join')) return <Users {...p} />
  if (type.includes('tournament')) return <Trophy {...p} />
  return <Bell {...p} />
}

function formatDateTime(value: string): string {
  const d = new Date(value)
  const day = String(d.getDate()).padStart(2, '0')
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const year = d.getFullYear()
  const h = String(d.getHours()).padStart(2, '0')
  const m = String(d.getMinutes()).padStart(2, '0')
  return `${day}/${month}/${year} ${h}:${m}`
}

async function openNotificationTarget(
  navigate: ReturnType<typeof useNavigate>,
  linkUrl: string | null,
  notificationType?: string,
) {
  if (!linkUrl) return
  try {
    const url = new URL(linkUrl)
    const startapp = url.searchParams.get('startapp')?.trim() ?? ''
    const hasConfirmInvitePrefix = startapp.startsWith('tournament_confirminvite_')
    const hasPayPrefix = startapp.startsWith('tournament_pay_')
    const code = hasConfirmInvitePrefix
      ? startapp.replace('tournament_confirminvite_', '').trim().toUpperCase()
      : hasPayPrefix
        ? startapp.replace('tournament_pay_', '').trim().toUpperCase()
        : startapp.replace('tournament_', '').trim().toUpperCase()
    const goToConfirmInvite = (hasConfirmInvitePrefix || notificationType === 'tournament_waitlist_invited') && !hasPayPrefix
    const openPayment = hasPayPrefix || notificationType === 'tournament_join_pay'
    if (startapp.startsWith('tournament_') && code) {
      const tournament = await tournamentsApi.byCode(code)
      const path = goToConfirmInvite
        ? `/tournaments/${tournament.id}/confirm-invite`
        : `/tournaments/${tournament.id}`
      navigate(path, { state: openPayment ? { openPayment: true } : undefined })
      return
    }
    window.open(linkUrl, '_blank', 'noopener,noreferrer')
  } catch {
    window.open(linkUrl, '_blank', 'noopener,noreferrer')
  }
}

export function NotificationsPage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  useEffect(() => {
    const handlePopState = () => {
      navigate('/profile', { replace: true })
    }

    window.addEventListener('popstate', handlePopState)
    return () => {
      window.removeEventListener('popstate', handlePopState)
    }
  }, [navigate])

  const { data: notifications, isLoading } = useQuery({
    queryKey: ['notifications'],
    queryFn: () => notificationsApi.list(100),
    staleTime: 15_000,
  })

  const { mutateAsync: markRead } = useMutation({
    mutationFn: (id: number) => notificationsApi.markRead(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
      queryClient.invalidateQueries({ queryKey: ['notifications', 'unread-count'] })
    },
  })

  const { mutate: markAllRead, isPending: isMarkingAll } = useMutation({
    mutationFn: () => notificationsApi.markAllRead(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
      queryClient.invalidateQueries({ queryKey: ['notifications', 'unread-count'] })
    },
  })

  async function handleOpen(item: AppNotification) {
    if (!item.is_read) {
      await markRead(item.id)
    }
    await openNotificationTarget(navigate, item.link_url, item.type)
  }

  if (isLoading) return <PageSpinner />

  if (isBloom) {
    const unreadCount = (notifications ?? []).filter((n) => !n.is_read).length
    return (
      <div className="flex flex-col min-h-full">
        <PageHeader title={tr('Уведомления')} backTo="/profile" />
        <div className="px-5 pb-6 flex flex-col">
          <div className="flex items-center justify-between">
            <span className="text-[11px] tracking-[0.18em] uppercase font-semibold text-[color:var(--bloom-accent)]">
              {unreadCount > 0 ? `${tr('Новые')} · ${unreadCount}` : tr('Все прочитаны')}
            </span>
            {unreadCount > 0 && (
              <button
                onClick={() => markAllRead()}
                disabled={isMarkingAll}
                className="text-[color:var(--bloom-accent)] text-[14px] font-semibold py-2.5 active:opacity-70 disabled:opacity-60"
              >
                {isMarkingAll ? '...' : tr('Прочитать все')}
              </button>
            )}
          </div>
          {!notifications || notifications.length === 0 ? (
            <p className="text-tg-muted text-sm text-center py-10">{tr('Пока уведомлений нет')}</p>
          ) : (
            notifications.map((item, idx) => (
              <button
                key={item.id}
                onClick={() => handleOpen(item)}
                className={`w-full text-left flex gap-3.5 py-3.5 active:opacity-70 ${idx > 0 ? 'border-t border-[color:var(--bloom-border)]' : ''}`}
              >
                <span className="w-[42px] h-[42px] shrink-0 rounded-full border border-[color:var(--bloom-border)] text-[color:var(--bloom-accent)] flex items-center justify-center">
                  {notificationIcon(item.type)}
                </span>
                <span className="flex-1 min-w-0">
                  <span className="flex justify-between gap-2">
                    <span className={`text-[15px] ${item.is_read ? 'font-semibold' : 'font-bold'} text-tg-text`}>{item.title}</span>
                    <span className="text-[12px] text-[color:var(--bloom-faint)] whitespace-nowrap">{relativeTime(item.created_at)}</span>
                  </span>
                  {item.body && <span className="block text-[14px] text-tg-muted mt-1 whitespace-pre-line">{item.body}</span>}
                </span>
                <span className="w-2 shrink-0 pt-1.5">
                  {!item.is_read && <span className="block w-2 h-2 rounded-full bg-[color:var(--bloom-accent)]" />}
                </span>
              </button>
            ))
          )}
          <LotusDivider className="mt-8" />
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col min-h-full">
      <PageHeader title={tr('Уведомления')} backTo="/profile" />

      <div className="px-4 pb-6 flex flex-col gap-3">
        <button
          onClick={() => markAllRead()}
          disabled={isMarkingAll}
          className="self-end bg-tg-card ui-text-secondary font-semibold px-3 py-1.5 rounded-full disabled:opacity-60"
        >
          {isMarkingAll ? '...' : tr('Прочитать все')}
        </button>

        {!notifications || notifications.length === 0 ? (
          <div className="bg-tg-card rounded-tg p-4 text-sm text-tg-muted text-center">
            {tr('Пока уведомлений нет')}
          </div>
        ) : (
          notifications.map((item) => (
            <button
              key={item.id}
              onClick={() => handleOpen(item)}
              className={`w-full text-left rounded-tg-sm p-3 border active:opacity-70 ${
                item.is_read ? 'bg-tg-card border-tg-border' : 'bg-tg-accent/10 border-tg-accent/40'
              }`}
            >
              <div className="flex items-start gap-2">
                {!item.is_read && <span className="mt-1 w-2 h-2 rounded-full bg-tg-accent flex-shrink-0" />}
                {item.is_read && <span className="mt-1 w-2 h-2 rounded-full bg-transparent flex-shrink-0" />}
                <div className="flex-1">
                  <p className="ui-body-strong">{item.title}</p>
                  {item.body && <p className="ui-text-secondary mt-1 whitespace-pre-line">{item.body}</p>}
                  <p className="text-tg-muted text-[11px] mt-2">{formatDateTime(item.created_at)}</p>
                </div>
                {item.link_url && <span className="ui-text-secondary">→</span>}
              </div>
            </button>
          ))
        )}
      </div>
    </div>
  )
}
