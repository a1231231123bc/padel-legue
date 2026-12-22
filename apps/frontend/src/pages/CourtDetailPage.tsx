import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Star, Volleyball } from 'lucide-react'
import { courtsApi } from '@/lib/api'
import { useBookingStore } from '@/stores/bookingStore'
import { PageHeader } from '@/components/ui/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { PageSpinner } from '@/components/ui/Spinner'
import { AMENITY_LABELS, COURT_TYPE_LABELS } from '@/lib/utils'
import { tr } from '@/i18n'

export function CourtDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const setCourt = useBookingStore((s) => s.setCourt)
  const resetDate = useBookingStore((s) => s.setDate)

  const { data: court, isLoading } = useQuery({
    queryKey: ['court', id],
    queryFn: () => courtsApi.get(Number(id)),
    enabled: !!id,
    staleTime: 60_000,
  })

  if (isLoading) return <PageSpinner />

  if (!court) {
    return (
      <div className="flex items-center justify-center min-h-[60vh] text-tg-muted text-sm">
        {tr('Корт не найден')}
      </div>
    )
  }

  function handleBook() {
    if (!court) return
    setCourt(court)
    resetDate('')
    navigate('/booking/datetime')
  }

  return (
    <div className="flex flex-col">
      {/* Image */}
      <div className="h-52 bg-gradient-to-br from-tg-accent2/30 to-tg-accent/20 relative flex items-center justify-center">
        {court.image_url ? (
          <img src={court.image_url} alt={court.name} className="w-full h-full object-cover" />
        ) : (
          <Volleyball className="h-14 w-14 opacity-25 text-tg-muted" strokeWidth={1.75} />
        )}
        {/* back button on top of image */}
        <div className="absolute top-0 left-0 right-0">
          <PageHeader title="" backTo="/courts" className="pt-3 bg-transparent" />
        </div>
        <div className="absolute top-3 right-3 flex items-center gap-1 bg-black/50 rounded-full px-2 py-0.5">
          <Star className="h-3.5 w-3.5 text-yellow-400 fill-current" />
          <span className="text-tg-text text-xs font-semibold">{court.rating.toFixed(1)}</span>
          <span className="text-tg-muted text-[10px]">({court.reviews_count})</span>
        </div>
      </div>

      {/* Content */}
      <div className="px-4 pt-4 pb-6 flex flex-col gap-4">
        {/* Title + type */}
        <div className="flex items-start justify-between gap-3">
          <div>
            <h1 className="text-tg-text font-extrabold text-xl leading-tight">{court.name}</h1>
            <p className="text-tg-muted text-sm mt-0.5">
              {court.surface} · {tr('до {n} чел.', { n: court.capacity })}
            </p>
          </div>
          <Badge variant={court.court_type === 'indoor' ? 'purple' : 'accent'}>
            {tr(COURT_TYPE_LABELS[court.court_type] ?? court.court_type)}
          </Badge>
        </div>

        {/* Price + hours */}
        <div className="bg-tg-card rounded-tg p-4 flex items-center justify-between">
          <div>
            <p className="ui-text-secondary mb-0.5">{tr('Стоимость')}</p>
            <p>
              <span className="text-tg-accent font-extrabold text-2xl">{court.price_per_hour}</span>
              <span className="text-tg-muted text-sm"> {court.currency}/{tr('час')}</span>
            </p>
          </div>
          <div className="text-right">
            <p className="ui-text-secondary mb-0.5">{tr('Часы работы')}</p>
            <p className="text-tg-text font-bold text-sm">
              {court.open_time.slice(0, 5)} – {court.close_time.slice(0, 5)}
            </p>
          </div>
        </div>

        {/* Description */}
        {court.description && (
          <div>
            <p className="ui-text-secondary font-semibold mb-1.5 uppercase tracking-wide">{tr('О корте')}</p>
            <p className="text-tg-text text-sm leading-relaxed whitespace-pre-line">{court.description}</p>
          </div>
        )}

        {/* Amenities */}
        {court.amenities.length > 0 && (
          <div>
            <p className="ui-text-secondary font-semibold mb-2 uppercase tracking-wide">{tr('Удобства')}</p>
            <div className="flex flex-wrap gap-2">
              {court.amenities.map((a) => (
                <span
                  key={a}
                  className="text-sm bg-tg-card border border-tg-border text-tg-text rounded-tg-sm px-3 py-1.5"
                >
                  {tr(AMENITY_LABELS[a] ?? a)}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Book button */}
        <button
          onClick={handleBook}
          className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mt-2"
        >
          {tr('Выбрать дату и время')}
        </button>
      </div>
    </div>
  )
}
