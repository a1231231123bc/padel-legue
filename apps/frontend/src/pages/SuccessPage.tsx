import { useLocation, useNavigate } from 'react-router-dom'
import type { Booking } from '@/lib/api'
import { formatDate, formatTime } from '@/lib/utils'

export function SuccessPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const booking = location.state?.booking as Booking | undefined

  if (!booking) {
    navigate('/home', { replace: true })
    return null
  }

  return (
    <div className="flex flex-col items-center px-4 pt-8 pb-6 min-h-full">
      {/* Icon */}
      <div className="w-20 h-20 rounded-full bg-tg-accent/20 flex items-center justify-center mb-4">
        <span className="text-4xl">🎾</span>
      </div>

      <h1 className="text-tg-text font-extrabold text-2xl mb-1">Готово!</h1>
      <p className="text-tg-muted text-sm mb-6 text-center">
        Корт успешно забронирован. Хорошей игры!
      </p>

      {/* Ticket */}
      <div className="w-full bg-tg-card rounded-tg p-5 mb-6 relative overflow-hidden">
        {/* Decorative circles for ticket look */}
        <div className="absolute -left-3 top-1/2 -translate-y-1/2 w-6 h-6 bg-tg-bg rounded-full" />
        <div className="absolute -right-3 top-1/2 -translate-y-1/2 w-6 h-6 bg-tg-bg rounded-full" />

        {/* Code */}
        <div className="text-center mb-4">
          <p className="text-tg-muted text-xs uppercase tracking-widest mb-1">Код бронирования</p>
          <p className="text-tg-accent font-extrabold text-3xl tracking-widest">{booking.code}</p>
        </div>

        <div className="border-t border-dashed border-tg-border mb-4" />

        <div className="flex flex-col gap-2.5">
          <TicketRow icon="📅" label="Дата" value={formatDate(booking.date)} />
          <TicketRow
            icon="⏱"
            label="Время"
            value={`${formatTime(booking.start_time)} – ${formatTime(booking.end_time)}`}
          />
          <TicketRow
            icon="💰"
            label="Сумма"
            value={`${booking.total_price} ${booking.currency}`}
          />
          <TicketRow
            icon="📋"
            label="Статус"
            value={booking.status === 'confirmed' ? '✓ Подтверждено' : '⏳ Ожидание'}
          />
        </div>
      </div>

      {/* Actions */}
      <button
        onClick={() => navigate('/bookings')}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3"
      >
        Мои брони
      </button>
      <button
        onClick={() => navigate('/home')}
        className="w-full bg-tg-card text-tg-text font-bold text-sm py-3 rounded-3xl active:opacity-70"
      >
        На главную
      </button>
    </div>
  )
}

function TicketRow({ icon, label, value }: { icon: string; label: string; value: string }) {
  return (
    <div className="flex items-center gap-3">
      <span className="text-base w-5 text-center">{icon}</span>
      <span className="text-tg-muted text-sm flex-1">{label}</span>
      <span className="text-tg-text text-sm font-semibold">{value}</span>
    </div>
  )
}
