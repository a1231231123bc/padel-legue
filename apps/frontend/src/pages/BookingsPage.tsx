import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Clock3, ClipboardList, Coins, Users } from 'lucide-react'
import { bookingsApi, type Booking } from '@/lib/api'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, formatDate, formatTime, STATUS_LABELS } from '@/lib/utils'
import { tr } from '@/i18n'

const TABS = [
  { value: undefined, label: 'Все' },
  { value: 'confirmed', label: 'Активные' },
  { value: 'completed', label: 'Завершённые' },
  { value: 'cancelled', label: 'Отменённые' },
] as const

function BookingCard({ booking }: { booking: Booking }) {
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)

  const status = STATUS_LABELS[booking.status] ?? { label: booking.status, className: '' }
  const canCancel = booking.status === 'confirmed' || booking.status === 'pending'

  const { mutate: cancel, isPending } = useMutation({
    mutationFn: () => bookingsApi.cancel(booking.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['bookings'] })
      setConfirming(false)
    },
  })

  return (
    <div className="bg-tg-card rounded-tg p-4">
      {/* Header */}
      <div className="flex items-start justify-between mb-3">
        <div>
          <p className="text-tg-accent font-extrabold text-base tracking-wide">{booking.code}</p>
          <p className="ui-text-secondary mt-0.5">{tr('Корт')} #{booking.court_id}</p>
        </div>
        <span className={cn('text-xs font-semibold px-2.5 py-1 rounded-full', status.className)}>
          {tr(status.label)}
        </span>
      </div>

      {/* Details */}
      <div className="flex flex-col gap-1.5 mb-3">
        <div className="flex items-center gap-2 text-sm">
          <CalendarDays className="h-4 w-4 text-tg-muted" strokeWidth={2} />
          <span className="text-tg-text">{formatDate(booking.date)}</span>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <Clock3 className="h-4 w-4 text-tg-muted" strokeWidth={2} />
          <span className="text-tg-text">
            {formatTime(booking.start_time)} – {formatTime(booking.end_time)} · {booking.duration_hours}{tr('ч')}
          </span>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <Coins className="h-4 w-4 text-tg-muted" strokeWidth={2} />
          <span className="text-tg-text">
            {booking.total_price} {booking.currency}
          </span>
        </div>
        {booking.players.length > 0 && (
          <div className="flex items-center gap-2 text-sm">
            <Users className="h-4 w-4 text-tg-muted" strokeWidth={2} />
            <span className="text-tg-text">{tr('{n} игрока', { n: booking.players.length + 1 })}</span>
          </div>
        )}
      </div>

      {/* Cancel */}
      {canCancel && !confirming && (
        <button
          onClick={() => setConfirming(true)}
          className="w-full border border-red-500/40 text-red-400 text-sm font-semibold py-2 rounded-3xl active:opacity-70"
        >
          {tr('Отменить бронь')}
        </button>
      )}
      {canCancel && confirming && (
        <div className="flex gap-2">
          <button
            onClick={() => setConfirming(false)}
            className="flex-1 bg-tg-secondary text-tg-muted text-sm font-semibold py-2 rounded-3xl active:opacity-70"
          >
            {tr('Нет')}
          </button>
          <button
            onClick={() => cancel()}
            disabled={isPending}
            className="flex-1 bg-red-500/20 text-red-400 text-sm font-semibold py-2 rounded-3xl active:opacity-70 disabled:opacity-50"
          >
            {isPending ? '...' : tr('Да, отменить')}
          </button>
        </div>
      )}
    </div>
  )
}

export function BookingsPage() {
  const [activeTab, setActiveTab] = useState<string | undefined>(undefined)

  const { data: bookings, isLoading } = useQuery({
    queryKey: ['bookings', activeTab],
    queryFn: () => bookingsApi.list(activeTab),
    staleTime: 30_000,
  })

  return (
    <div>
      <div className="px-4 pt-4 pb-2">
        <p className="bloom-title text-tg-text font-extrabold text-lg mb-3">{tr('Мои брони')}</p>

        {/* Tabs */}
        <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-none">
          {TABS.map((tab) => (
            <button
              key={String(tab.value)}
              onClick={() => setActiveTab(tab.value)}
              className={cn(
                'flex-shrink-0 text-xs font-bold px-3.5 py-1.5 rounded-full transition-colors',
                activeTab === tab.value
                  ? 'bg-tg-accent text-tg-btn-text'
                  : 'bg-tg-card text-tg-muted',
              )}
            >
              {tr(tab.label)}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <PageSpinner />
      ) : bookings && bookings.length > 0 ? (
        <div className="px-4 pb-4 flex flex-col gap-3 mt-3">
          {bookings.map((b) => (
            <BookingCard key={b.id} booking={b} />
          ))}
        </div>
      ) : (
        <div className="flex flex-col items-center justify-center py-16 px-4 text-center">
          <ClipboardList className="h-12 w-12 mb-4 opacity-40 text-tg-muted" strokeWidth={1.75} />
          <p className="text-tg-text font-bold mb-1">{tr('Нет броней')}</p>
          <p className="text-tg-muted text-sm">{tr('Забронируй первый корт и сыграй!')}</p>
        </div>
      )}
    </div>
  )
}
