import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { notificationsApi, tournamentsApi, type AppNotification } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'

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

  return (
    <div className="flex flex-col min-h-full">
      <PageHeader title="Уведомления" backTo="/profile" />

      <div className="px-4 pb-6 flex flex-col gap-3">
        <button
          onClick={() => markAllRead()}
          disabled={isMarkingAll}
          className="self-end bg-tg-card ui-text-secondary font-semibold px-3 py-1.5 rounded-full disabled:opacity-60"
        >
          {isMarkingAll ? '...' : 'Прочитать все'}
        </button>

        {!notifications || notifications.length === 0 ? (
          <div className="bg-tg-card rounded-tg p-4 text-sm text-tg-muted text-center">
            Пока уведомлений нет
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
