import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Volleyball } from 'lucide-react'
import { courtsApi, type Court } from '@/lib/api'
import { useBookingStore } from '@/stores/bookingStore'
import { Badge } from '@/components/ui/Badge'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, COURT_TYPE_LABELS, AMENITY_LABELS } from '@/lib/utils'
import { tr } from '@/i18n'

const FILTERS = [
  { value: '', label: 'Все' },
  { value: 'indoor', label: 'Крытые' },
  { value: 'outdoor', label: 'Открытые' },
]

function CourtRow({ court }: { court: Court }) {
  const navigate = useNavigate()
  const setCourt = useBookingStore((s) => s.setCourt)

  function handleTap() {
    setCourt(court)
    navigate(`/courts/${court.id}`)
  }

  return (
    <div
      className="bg-tg-card rounded-tg overflow-hidden active:opacity-80 transition-opacity cursor-pointer"
      onClick={handleTap}
    >
      <div className="h-40 bg-gradient-to-br from-tg-accent2/30 to-tg-accent/20 relative flex items-center justify-center">
        {court.image_url ? (
          <img src={court.image_url} alt={court.name} className="w-full h-full object-cover" />
        ) : (
          <Volleyball className="h-12 w-12 opacity-30 text-tg-muted" strokeWidth={1.75} />
        )}
        <div className="absolute top-3 left-3">
          <Badge variant={court.court_type === 'indoor' ? 'purple' : 'accent'}>
            {tr(COURT_TYPE_LABELS[court.court_type] ?? court.court_type)}
          </Badge>
        </div>
        <div className="absolute top-3 right-3 flex items-center gap-1 bg-black/40 rounded-full px-2 py-0.5">
          <span className="text-yellow-400 text-xs">★</span>
          <span className="text-tg-text text-xs font-semibold">{court.rating.toFixed(1)}</span>
          <span className="text-tg-muted text-[10px]">({court.reviews_count})</span>
        </div>
      </div>

      <div className="p-4">
        <div className="flex items-start justify-between mb-1">
          <p className="text-tg-text font-extrabold text-base">{court.name}</p>
          <div className="text-right">
            <span className="text-tg-accent font-extrabold">{court.price_per_hour}</span>
            <span className="ui-text-secondary"> {court.currency}/{tr('ч')}</span>
          </div>
        </div>

        <p className="ui-text-secondary mb-3">
          {court.surface} · {tr('до {n} чел.', { n: court.capacity })} · {court.open_time.slice(0, 5)}–{court.close_time.slice(0, 5)}
        </p>

        {court.amenities.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mb-3">
            {court.amenities.map((a) => (
              <span key={a} className="text-[11px] bg-white/5 text-tg-muted rounded-full px-2.5 py-0.5">
                {tr(AMENITY_LABELS[a] ?? a)}
              </span>
            ))}
          </div>
        )}

        <button
          onClick={(e) => { e.stopPropagation(); handleTap() }}
          className="w-full bg-tg-accent text-tg-btn-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70"
        >
          {tr('Выбрать время')}
        </button>
      </div>
    </div>
  )
}

export function CourtsPage() {
  const [filter, setFilter] = useState('')

  const { data: courts, isLoading } = useQuery({
    queryKey: ['courts', filter],
    queryFn: () => courtsApi.list(filter || undefined),
    staleTime: 60_000,
  })

  return (
    <div>
      <div className="px-4 pt-4 pb-2">
        <p className="bloom-title text-tg-text font-extrabold text-lg mb-3">{tr('Корты')}</p>
        <div className="flex gap-2">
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
              {tr(f.label)}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <PageSpinner />
      ) : (
        <div className="px-4 pb-4 flex flex-col gap-4 mt-3">
          {courts?.map((court) => (
            <CourtRow key={court.id} court={court} />
          ))}
        </div>
      )}
    </div>
  )
}
