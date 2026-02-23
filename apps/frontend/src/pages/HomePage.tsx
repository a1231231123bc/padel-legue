import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { courtsApi, usersApi, type Court } from '@/lib/api'
import { getTgUser } from '@/lib/telegram'
import { useBookingStore } from '@/stores/bookingStore'
import { Badge } from '@/components/ui/Badge'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, COURT_TYPE_LABELS, AMENITY_LABELS } from '@/lib/utils'

const FILTERS = [
  { value: '', label: 'Все' },
  { value: 'indoor', label: 'Крытые' },
  { value: 'outdoor', label: 'Открытые' },
]

function CourtCard({ court }: { court: Court }) {
  const navigate = useNavigate()
  const setCourt = useBookingStore((s) => s.setCourt)

  function handleBook() {
    setCourt(court)
    navigate(`/courts/${court.id}`)
  }

  const typeLabel = COURT_TYPE_LABELS[court.court_type] ?? court.court_type
  const amenityChips = court.amenities.slice(0, 3).map((a) => AMENITY_LABELS[a] ?? a)

  return (
    <div
      className="flex-shrink-0 w-64 bg-tg-card rounded-tg overflow-hidden cursor-pointer active:opacity-80 transition-opacity"
      onClick={handleBook}
    >
      {/* Image placeholder */}
      <div className="h-36 bg-gradient-to-br from-tg-accent2/30 to-tg-accent/20 relative flex items-center justify-center">
        {court.image_url ? (
          <img src={court.image_url} alt={court.name} className="w-full h-full object-cover" />
        ) : (
          <span className="text-4xl opacity-40">🎾</span>
        )}
        <div className="absolute top-2.5 left-2.5">
          <Badge variant={court.court_type === 'indoor' ? 'purple' : 'accent'}>
            {typeLabel}
          </Badge>
        </div>
        <div className="absolute top-2.5 right-2.5 flex items-center gap-1 bg-black/40 rounded-full px-2 py-0.5">
          <span className="text-yellow-400 text-xs">★</span>
          <span className="text-tg-text text-xs font-semibold">{court.rating.toFixed(1)}</span>
        </div>
      </div>

      <div className="p-3">
        <p className="text-tg-text font-extrabold text-sm leading-tight mb-1">{court.name}</p>
        <p className="text-tg-muted text-xs mb-2">{court.surface} · до {court.capacity} чел.</p>

        {amenityChips.length > 0 && (
          <div className="flex flex-wrap gap-1 mb-3">
            {amenityChips.map((chip) => (
              <span key={chip} className="text-[10px] bg-white/5 text-tg-muted rounded-full px-2 py-0.5">
                {chip}
              </span>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between">
          <div>
            <span className="text-tg-accent font-extrabold text-base">{court.price_per_hour}</span>
            <span className="text-tg-muted text-xs"> {court.currency}/час</span>
          </div>
          <button
            onClick={(e) => { e.stopPropagation(); handleBook() }}
            className="text-xs font-bold bg-tg-accent text-tg-btn-text px-3 py-1.5 rounded-full active:opacity-70"
          >
            Забронировать
          </button>
        </div>
      </div>
    </div>
  )
}

export function HomePage() {
  const [filter, setFilter] = useState('')
  const navigate = useNavigate()
  const tgUser = getTgUser()

  const { data: user } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })

  const { data: courts, isLoading } = useQuery({
    queryKey: ['courts', filter],
    queryFn: () => courtsApi.list(filter || undefined),
    staleTime: 60_000,
  })

  const firstName = user?.first_name || tgUser?.first_name || 'Игрок'
  const lastName = user?.last_name || tgUser?.last_name
  const photoUrl = user?.photo_url || tgUser?.photo_url

  return (
    <div className="flex flex-col min-h-full">
      {/* Top bar */}
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <div>
          <p className="text-tg-muted text-xs">Добро пожаловать 👋</p>
          <p className="text-tg-text font-extrabold text-base leading-tight">
            {firstName}
          </p>
        </div>
        <button onClick={() => navigate('/profile')} className="active:opacity-70">
          <Avatar
            firstName={firstName}
            lastName={lastName}
            photoUrl={photoUrl}
            size="md"
          />
        </button>
      </div>

      {/* Hero banner */}
      <div className="mx-4 mb-4 rounded-tg bg-gradient-to-br from-tg-accent2/80 to-tg-accent/60 p-4 relative overflow-hidden">
        <div className="absolute right-3 top-1/2 -translate-y-1/2 text-5xl opacity-20">🎾</div>
        <p className="text-tg-text text-xs font-semibold opacity-80 mb-1">Лучшие корты города</p>
        <p className="text-tg-text font-extrabold text-lg leading-tight mb-3">
          Играй сегодня —<br />бронируй прямо сейчас
        </p>
        <button
          onClick={() => navigate('/courts')}
          className="bg-white/15 text-tg-text text-sm font-bold px-4 py-1.5 rounded-full active:opacity-70"
        >
          Смотреть все →
        </button>
      </div>

      {/* Filter tabs */}
      <div className="flex gap-2 px-4 mb-3">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            onClick={() => setFilter(f.value)}
            className={cn(
              'text-xs font-bold px-3.5 py-1.5 rounded-full transition-colors',
              filter === f.value
                ? 'bg-tg-accent text-tg-btn-text'
                : 'bg-tg-card text-tg-muted',
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Courts horizontal scroll */}
      <div className="px-4 mb-2">
        <p className="text-tg-text font-extrabold text-sm mb-3">Доступные корты</p>
        {isLoading ? (
          <PageSpinner />
        ) : (
          <div className="flex gap-3 overflow-x-auto pb-2 -mx-0 scrollbar-none">
            {courts?.map((court) => (
              <CourtCard key={court.id} court={court} />
            ))}
          </div>
        )}
      </div>

      {/* Bot banner */}
      <div className="mx-4 mt-2 mb-4 rounded-tg-sm bg-tg-card border border-tg-border p-3.5 flex items-center gap-3">
        <span className="text-3xl flex-shrink-0">🤖</span>
        <div className="flex-1 min-w-0">
          <p className="text-tg-text text-xs font-bold mb-0.5">Получи напоминание</p>
          <p className="text-tg-muted text-[11px] leading-tight">
            Бот пришлёт уведомление за 1 час до игры
          </p>
        </div>
        <a
          href="https://t.me/PadelBooking66_bot"
          target="_blank"
          rel="noreferrer"
          className="text-[11px] font-bold text-tg-accent whitespace-nowrap active:opacity-70"
        >
          Открыть
        </a>
      </div>
    </div>
  )
}
