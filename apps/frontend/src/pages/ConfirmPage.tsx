import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { Banknote, CreditCard, Smartphone } from 'lucide-react'
import { bookingsApi } from '@/lib/api'
import { useBookingStore } from '@/stores/bookingStore'
import { PageHeader } from '@/components/ui/PageHeader'
import { Avatar } from '@/components/ui/Avatar'
import { Spinner } from '@/components/ui/Spinner'
import { cn, formatDate, formatTime } from '@/lib/utils'

const PAYMENT_METHODS = [
  { value: 'card', label: 'Картой на месте', icon: CreditCard },
  { value: 'cash', label: 'Наличными', icon: Banknote },
  { value: 'online', label: 'Онлайн', icon: Smartphone },
]

export function ConfirmPage() {
  const navigate = useNavigate()
  const { draft, setPaymentMethod, reset } = useBookingStore()
  const [payment, setPayment] = useState(draft.paymentMethod || 'card')

  const { mutate, isPending, isError } = useMutation({
    mutationFn: () =>
      bookingsApi.create({
        court_id: draft.court!.id,
        date: draft.date,
        start_time: draft.startTime + ':00',
        duration_hours: draft.durationHours,
        player_ids: draft.players.map((p) => p.id),
        payment_method: payment,
      }),
    onSuccess: (booking) => {
      reset()
      navigate('/booking/success', { state: { booking } })
    },
  })

  function handleSubmit() {
    if (!draft.court || !draft.date || !draft.startTime) return
    setPaymentMethod(payment)
    mutate()
  }

  const totalPrice = draft.court ? draft.court.price_per_hour * draft.durationHours : 0
  const currency = draft.court?.currency ?? 'AED'

  // Estimate end time
  function calcEndTime() {
    if (!draft.startTime) return ''
    const [h, m] = draft.startTime.split(':').map(Number)
    const totalMin = h * 60 + m + draft.durationHours * 60
    const eh = Math.floor(totalMin / 60) % 24
    const em = totalMin % 60
    return `${String(eh).padStart(2, '0')}:${String(em).padStart(2, '0')}`
  }

  return (
    <div className="flex flex-col">
      <PageHeader title="Подтверждение" backTo="/booking/players" />

      <div className="px-4 flex flex-col gap-4 pb-6">
        {/* Summary card */}
        <div className="bg-tg-card rounded-tg p-4">
          <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-3">Детали брони</p>

          <div className="flex flex-col gap-2.5">
            <Row label="Корт" value={draft.court?.name ?? '—'} />
            <Row label="Дата" value={draft.date ? formatDate(draft.date) : '—'} />
            <Row
              label="Время"
              value={draft.startTime ? `${formatTime(draft.startTime)} – ${calcEndTime()} (${draft.durationHours}ч)` : '—'}
            />
            <Row label="Поверхность" value={draft.court?.surface ?? '—'} />
          </div>

          <div className="border-t border-tg-border mt-3 pt-3 flex items-center justify-between">
            <p className="text-tg-muted text-sm">Итого</p>
            <p>
              <span className="text-tg-accent font-extrabold text-xl">{totalPrice}</span>
              <span className="text-tg-muted text-sm"> {currency}</span>
            </p>
          </div>
        </div>

        {/* Players */}
        {draft.players.length > 0 && (
          <div className="bg-tg-card rounded-tg p-4">
            <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-3">
              Игроки ({draft.players.length + 1})
            </p>
            <div className="flex gap-3 flex-wrap">
              <div className="flex flex-col items-center gap-1">
                <div className="w-10 h-10 rounded-full bg-tg-accent flex items-center justify-center">
                  <span className="text-tg-btn-text font-extrabold text-sm">Я</span>
                </div>
                <span className="text-[10px] text-tg-muted">Вы</span>
              </div>
              {draft.players.map((p) => (
                <div key={p.id} className="flex flex-col items-center gap-1">
                  <Avatar firstName={p.first_name} lastName={p.last_name} size="sm" />
                  <span className="text-[10px] text-tg-muted truncate max-w-[40px]">{p.first_name}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Payment method */}
        <div className="bg-tg-card rounded-tg p-4">
          <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-3">Способ оплаты</p>
          <div className="flex flex-col gap-2">
            {PAYMENT_METHODS.map((m) => (
              <button
                key={m.value}
                onClick={() => setPayment(m.value)}
                className={cn(
                  'flex items-center gap-3 px-3 py-2.5 rounded-tg-sm border transition-colors text-left',
                  payment === m.value
                    ? 'border-tg-accent bg-tg-accent/10'
                    : 'border-tg-border bg-transparent',
                )}
              >
                <div className={cn(
                  'w-4 h-4 rounded-full border-2 flex-shrink-0 flex items-center justify-center',
                  payment === m.value ? 'border-tg-accent' : 'border-tg-muted',
                )}>
                  {payment === m.value && (
                    <div className="w-2 h-2 rounded-full bg-tg-accent" />
                  )}
                </div>
                <span className={cn('text-sm font-semibold', payment === m.value ? 'text-tg-text' : 'text-tg-muted')}>
                  <span className="inline-flex items-center gap-2">
                    <m.icon className="h-4 w-4" strokeWidth={2} />
                    {m.label}
                  </span>
                </span>
              </button>
            ))}
          </div>
        </div>

        {isError && (
          <p className="text-red-400 text-sm text-center">Ошибка при создании брони. Попробуй ещё раз.</p>
        )}

        {/* Submit */}
        <button
          onClick={handleSubmit}
          disabled={isPending}
          className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 flex items-center justify-center gap-2 disabled:opacity-70"
        >
          {isPending ? <Spinner className="w-5 h-5" /> : null}
          Забронировать за {totalPrice} {currency}
        </button>
      </div>
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-tg-muted text-sm">{label}</span>
      <span className="text-tg-text text-sm font-semibold">{value}</span>
    </div>
  )
}
