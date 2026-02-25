import { useState, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Volleyball } from 'lucide-react'
import { courtsApi } from '@/lib/api'
import { useBookingStore } from '@/stores/bookingStore'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'

const DURATION_OPTIONS = [1, 1.5, 2]

// Build next 14 days starting from today
function buildCalendarDays(): { dateStr: string; day: number; weekday: string }[] {
  const result = []
  const today = new Date()
  for (let i = 0; i < 14; i++) {
    const d = new Date(today)
    d.setDate(today.getDate() + i)
    const dateStr = d.toISOString().slice(0, 10)
    const day = d.getDate()
    const weekday = d.toLocaleDateString('ru-RU', { weekday: 'short' })
    result.push({ dateStr, day, weekday })
  }
  return result
}

export function DateTimePage() {
  const navigate = useNavigate()
  const { draft, setDate, setStartTime, setDurationHours } = useBookingStore()
  const calendarDays = useMemo(() => buildCalendarDays(), [])

  const [selectedDate, setSelectedDate] = useState(draft.date || calendarDays[0].dateStr)
  const [selectedTime, setSelectedTime] = useState(draft.startTime || '')
  const [duration, setDuration] = useState(draft.durationHours || 1)

  const courtId = draft.court?.id

  const { data: slots, isFetching } = useQuery({
    queryKey: ['slots', courtId, selectedDate],
    queryFn: () => courtsApi.slots(courtId!, selectedDate),
    enabled: !!courtId && !!selectedDate,
    staleTime: 30_000,
  })

  function handleContinue() {
    if (!selectedDate || !selectedTime) return
    setDate(selectedDate)
    setStartTime(selectedTime)
    setDurationHours(duration)
    navigate('/booking/players')
  }

  const canContinue = !!selectedDate && !!selectedTime

  return (
    <div className="flex flex-col">
      <PageHeader title="Дата и время" backTo={`/courts/${courtId ?? ''}`} />

      {/* Court info */}
      {draft.court && (
        <div className="mx-4 mb-4 bg-tg-card rounded-tg p-3 flex items-center gap-3">
          <div className="w-10 h-10 rounded-tg-sm bg-gradient-to-br from-tg-accent2/40 to-tg-accent/30 flex items-center justify-center flex-shrink-0">
            <Volleyball className="h-5 w-5 text-tg-text/80" strokeWidth={2} />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-tg-text font-bold text-sm truncate">{draft.court.name}</p>
            <p className="text-tg-muted text-xs">{draft.court.price_per_hour} {draft.court.currency}/час</p>
          </div>
        </div>
      )}

      {/* Date picker */}
      <div className="px-4 mb-4">
        <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-2">Дата</p>
        <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-none -mx-0">
          {calendarDays.map(({ dateStr, day, weekday }) => {
            const isSelected = dateStr === selectedDate
            return (
              <button
                key={dateStr}
                onClick={() => {
                  setSelectedDate(dateStr)
                  setSelectedTime('')
                }}
                className={cn(
                  'flex-shrink-0 flex flex-col items-center w-12 py-2 rounded-tg-sm transition-colors',
                  isSelected
                    ? 'bg-tg-accent text-tg-btn-text'
                    : 'bg-tg-card text-tg-muted',
                )}
              >
                <span className={cn('text-[10px] font-semibold', isSelected ? 'opacity-70' : '')}>
                  {weekday}
                </span>
                <span className="text-base font-extrabold leading-tight">{day}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Duration */}
      <div className="px-4 mb-4">
        <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-2">Продолжительность</p>
        <div className="flex gap-2">
          {DURATION_OPTIONS.map((d) => (
            <button
              key={d}
              onClick={() => setDuration(d)}
              className={cn(
                'flex-1 py-2 rounded-tg-sm text-sm font-bold transition-colors',
                duration === d
                  ? 'bg-tg-accent text-tg-btn-text'
                  : 'bg-tg-card text-tg-muted',
              )}
            >
              {d}ч
            </button>
          ))}
        </div>
      </div>

      {/* Time slots */}
      <div className="px-4 mb-6">
        <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide mb-2">
          Время начала
          {isFetching && <Spinner className="inline ml-2 w-3 h-3" />}
        </p>
        {slots && slots.length > 0 ? (
          <div className="grid grid-cols-4 gap-2">
            {slots.map((slot) => {
              const timeShort = slot.time.slice(0, 5)
              const isSelected = timeShort === selectedTime
              return (
                <button
                  key={slot.time}
                  disabled={!slot.is_available}
                  onClick={() => setSelectedTime(timeShort)}
                  className={cn(
                    'py-2 rounded-tg-sm text-sm font-bold transition-colors',
                    !slot.is_available && 'opacity-30 cursor-not-allowed',
                    slot.is_available && isSelected && 'bg-tg-accent text-tg-btn-text',
                    slot.is_available && !isSelected && 'bg-tg-card text-tg-text hover:bg-tg-card/80',
                  )}
                >
                  {timeShort}
                </button>
              )
            })}
          </div>
        ) : (
          !isFetching && (
            <p className="text-tg-muted text-sm text-center py-4">
              Нет доступных слотов на этот день
            </p>
          )
        )}
      </div>

      {/* Footer */}
      <div className="px-4 pb-4">
        {canContinue && (
          <div className="bg-tg-card rounded-tg-sm p-3 mb-3 flex items-center justify-between">
            <div>
              <p className="text-tg-muted text-xs">Итого</p>
              <p className="text-tg-text font-bold text-sm">
                {selectedTime} · {duration}ч
              </p>
            </div>
            {draft.court && (
              <p>
                <span className="text-tg-accent font-extrabold">
                  {draft.court.price_per_hour * duration}
                </span>
                <span className="text-tg-muted text-xs"> {draft.court.currency}</span>
              </p>
            )}
          </div>
        )}
        <button
          onClick={handleContinue}
          disabled={!canContinue}
          className={cn(
            'w-full font-extrabold text-[15px] py-3.5 rounded-3xl transition-opacity',
            canContinue
              ? 'bg-tg-accent text-tg-btn-text active:opacity-70'
              : 'bg-tg-card text-tg-muted cursor-not-allowed',
          )}
        >
          Далее — Игроки
        </button>
      </div>
    </div>
  )
}
