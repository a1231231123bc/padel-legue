import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { tournamentsApi, type TournamentFormat } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner, PageSpinner } from '@/components/ui/Spinner'
import { cn, COURT_TYPE_LABELS } from '@/lib/utils'

const FORMAT_OPTIONS: { value: TournamentFormat; label: string; desc: string }[] = [
  { value: 'round_robin', label: '🔄 Круговой', desc: 'Все против всех — побеждает набравший больше очков' },
  { value: 'single_elimination', label: '⚡ Олимпийка', desc: 'Проигравший выбывает — победитель финала чемпион' },
]

const DURATION_OPTIONS = [1, 1.5, 2]

// Steps: info → datetime → courts → confirm
type Step = 'info' | 'datetime' | 'courts' | 'confirm'

export function CreateTournamentPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // Step 1 — info
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [format, setFormat] = useState<TournamentFormat>('round_robin')

  // Step 2 — datetime
  const [date, setDate] = useState('')
  const [startTime, setStartTime] = useState('10:00')
  const [duration, setDuration] = useState(1.5)

  // Step 3 — courts
  const [selectedCourtIds, setSelectedCourtIds] = useState<number[]>([])

  const [step, setStep] = useState<Step>('info')

  // Load available courts when on step 3
  const { data: availableCourts, isFetching: loadingCourts } = useQuery({
    queryKey: ['available-courts', date, startTime, duration],
    queryFn: () => tournamentsApi.availableCourts(date, startTime, duration),
    enabled: step === 'courts' && !!date && !!startTime,
    staleTime: 30_000,
  })

  const { mutate: create, isPending, isError, error } = useMutation({
    mutationFn: () =>
      tournamentsApi.create({
        title,
        description: description || undefined,
        format,
        date,
        start_time: startTime,
        court_ids: selectedCourtIds,
        duration_hours: duration,
      }),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      navigate(`/tournaments/${t.id}`)
    },
  })

  function toggleCourt(id: number) {
    setSelectedCourtIds(prev =>
      prev.includes(id) ? prev.filter(c => c !== id) : [...prev, id]
    )
  }

  const maxParticipants = selectedCourtIds.length * 4
  const errorMsg = isError ? (error as any)?.response?.data?.detail ?? 'Ошибка создания' : null

  // ── Step indicators ─────────────────────────────────────────────────────
  const steps: { key: Step; label: string }[] = [
    { key: 'info', label: 'Инфо' },
    { key: 'datetime', label: 'Дата' },
    { key: 'courts', label: 'Корты' },
    { key: 'confirm', label: 'Готово' },
  ]
  const stepIdx = steps.findIndex(s => s.key === step)

  return (
    <div className="flex flex-col min-h-full">
      <PageHeader title="Новый турнир" backTo="/tournaments" />

      {/* Step progress */}
      <div className="flex items-center px-4 mb-6 gap-0">
        {steps.map((s, i) => (
          <div key={s.key} className="flex items-center flex-1">
            <div className={cn(
              'w-7 h-7 rounded-full flex items-center justify-center text-xs font-extrabold flex-shrink-0 transition-colors',
              i < stepIdx ? 'bg-tg-accent text-tg-btn-text' :
              i === stepIdx ? 'bg-tg-accent text-tg-btn-text ring-4 ring-tg-accent/20' :
              'bg-tg-card text-tg-muted',
            )}>
              {i < stepIdx ? '✓' : i + 1}
            </div>
            {i < steps.length - 1 && (
              <div className={cn('flex-1 h-0.5 mx-1', i < stepIdx ? 'bg-tg-accent' : 'bg-tg-border')} />
            )}
          </div>
        ))}
      </div>

      <div className="px-4 flex flex-col gap-5 flex-1 pb-8">

        {/* ── Step 1: Info ── */}
        {step === 'info' && (
          <>
            <div>
              <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-1.5">
                Название *
              </label>
              <input
                type="text"
                value={title}
                onChange={e => setTitle(e.target.value)}
                placeholder="Летний кубок по падел"
                className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
              />
            </div>

            <div>
              <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-1.5">
                Описание
              </label>
              <textarea
                value={description}
                onChange={e => setDescription(e.target.value)}
                placeholder="Правила, призы, дресс-код..."
                rows={3}
                className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors resize-none"
              />
            </div>

            <div>
              <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-2">
                Формат *
              </label>
              <div className="flex flex-col gap-2">
                {FORMAT_OPTIONS.map(opt => (
                  <button
                    key={opt.value}
                    onClick={() => setFormat(opt.value)}
                    className={cn(
                      'flex items-start gap-3 p-3 rounded-tg-sm border text-left transition-colors',
                      format === opt.value ? 'border-tg-accent bg-tg-accent/10' : 'border-tg-border bg-tg-card',
                    )}
                  >
                    <div className={cn(
                      'w-4 h-4 rounded-full border-2 flex-shrink-0 mt-0.5 flex items-center justify-center',
                      format === opt.value ? 'border-tg-accent' : 'border-tg-muted',
                    )}>
                      {format === opt.value && <div className="w-2 h-2 rounded-full bg-tg-accent" />}
                    </div>
                    <div>
                      <p className="text-tg-text text-sm font-bold">{opt.label}</p>
                      <p className="text-tg-muted text-xs mt-0.5">{opt.desc}</p>
                    </div>
                  </button>
                ))}
              </div>
            </div>

            <button
              onClick={() => setStep('datetime')}
              disabled={!title.trim()}
              className={cn(
                'w-full font-extrabold text-[15px] py-3.5 rounded-3xl mt-auto',
                title.trim() ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
              )}
            >
              Далее →
            </button>
          </>
        )}

        {/* ── Step 2: Date & Time ── */}
        {step === 'datetime' && (
          <>
            <div className="flex gap-3">
              <div className="flex-1">
                <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-1.5">
                  Дата *
                </label>
                <input
                  type="date"
                  value={date}
                  onChange={e => { setDate(e.target.value); setSelectedCourtIds([]) }}
                  min={new Date().toISOString().slice(0, 10)}
                  className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                />
              </div>
              <div className="w-28">
                <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-1.5">
                  Время
                </label>
                <input
                  type="time"
                  value={startTime}
                  onChange={e => { setStartTime(e.target.value); setSelectedCourtIds([]) }}
                  className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                />
              </div>
            </div>

            <div>
              <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-2">
                Длительность матча
              </label>
              <div className="flex gap-2">
                {DURATION_OPTIONS.map(d => (
                  <button
                    key={d}
                    onClick={() => { setDuration(d); setSelectedCourtIds([]) }}
                    className={cn(
                      'flex-1 py-2.5 rounded-tg-sm text-sm font-bold transition-colors',
                      duration === d ? 'bg-tg-accent text-tg-btn-text' : 'bg-tg-card text-tg-muted',
                    )}
                  >
                    {d}ч
                  </button>
                ))}
              </div>
            </div>

            <div className="bg-tg-card rounded-tg-sm p-3">
              <p className="text-tg-muted text-xs text-center">
                На следующем шаге покажем корты, свободные именно в это время
              </p>
            </div>

            <div className="flex gap-3 mt-auto">
              <button onClick={() => setStep('info')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                ← Назад
              </button>
              <button
                onClick={() => setStep('courts')}
                disabled={!date}
                className={cn(
                  'flex-1 font-extrabold text-sm py-3 rounded-3xl',
                  date ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
                )}
              >
                Выбрать корты →
              </button>
            </div>
          </>
        )}

        {/* ── Step 3: Courts ── */}
        {step === 'courts' && (
          <>
            <div>
              <p className="text-tg-text font-bold text-sm mb-1">
                Свободные корты {date} в {startTime}
              </p>
              <p className="text-tg-muted text-xs mb-3">
                Отметь нужные — система автоматически создаст бронирования
              </p>

              {loadingCourts ? (
                <PageSpinner />
              ) : availableCourts && availableCourts.length > 0 ? (
                <div className="flex flex-col gap-2">
                  {availableCourts.map(court => {
                    const selected = selectedCourtIds.includes(court.id)
                    return (
                      <button
                        key={court.id}
                        onClick={() => toggleCourt(court.id)}
                        className={cn(
                          'flex items-center gap-3 p-3 rounded-tg-sm border text-left transition-colors active:opacity-80',
                          selected ? 'border-tg-accent bg-tg-accent/10' : 'border-tg-border bg-tg-card',
                        )}
                      >
                        <div className={cn(
                          'w-5 h-5 rounded border-2 flex-shrink-0 flex items-center justify-center transition-colors',
                          selected ? 'border-tg-accent bg-tg-accent' : 'border-tg-muted',
                        )}>
                          {selected && <span className="text-tg-btn-text text-xs font-bold">✓</span>}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-tg-text text-sm font-bold">{court.name}</p>
                          <p className="text-tg-muted text-xs">
                            {court.surface} · {COURT_TYPE_LABELS[court.court_type]}
                          </p>
                        </div>
                        <div className="text-right flex-shrink-0">
                          <p className="text-tg-accent text-sm font-extrabold">
                            {Math.round(court.price_per_hour * duration)}
                          </p>
                          <p className="text-tg-muted text-[10px]">{court.currency}</p>
                        </div>
                      </button>
                    )
                  })}
                </div>
              ) : (
                <div className="bg-tg-card rounded-tg-sm p-6 text-center">
                  <span className="text-3xl block mb-2">😔</span>
                  <p className="text-tg-text font-bold mb-1">Нет свободных кортов</p>
                  <p className="text-tg-muted text-xs">Попробуй другое время или дату</p>
                </div>
              )}
            </div>

            {selectedCourtIds.length > 0 && (
              <div className="bg-tg-accent/10 border border-tg-accent/30 rounded-tg-sm p-3 text-center">
                <p className="text-tg-accent font-extrabold">
                  🏆 {selectedCourtIds.length} {selectedCourtIds.length === 1 ? 'корт' : selectedCourtIds.length <= 4 ? 'корта' : 'кортов'} · до {maxParticipants} участников
                </p>
                <p className="text-tg-muted text-xs mt-0.5">
                  Стоимость: {availableCourts?.filter(c => selectedCourtIds.includes(c.id)).reduce((s, c) => s + c.price_per_hour * duration, 0).toFixed(0)} {availableCourts?.[0]?.currency ?? 'AED'}
                </p>
              </div>
            )}

            <div className="flex gap-3 mt-auto">
              <button onClick={() => setStep('datetime')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                ← Назад
              </button>
              <button
                onClick={() => setStep('confirm')}
                disabled={selectedCourtIds.length === 0}
                className={cn(
                  'flex-1 font-extrabold text-sm py-3 rounded-3xl',
                  selectedCourtIds.length > 0 ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
                )}
              >
                Далее →
              </button>
            </div>
          </>
        )}

        {/* ── Step 4: Confirm ── */}
        {step === 'confirm' && (
          <>
            <div className="bg-tg-card rounded-tg p-4 flex flex-col gap-3">
              <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide">Сводка турнира</p>
              <Row label="Название" value={title} />
              <Row label="Формат" value={format === 'round_robin' ? 'Круговой' : 'Олимпийка'} />
              <Row label="Дата" value={date} />
              <Row label="Время" value={`${startTime} · ${duration}ч на матч`} />
              <Row label="Кортов" value={`${selectedCourtIds.length} шт.`} />
              <div className="border-t border-tg-border pt-3 flex justify-between">
                <span className="text-tg-muted text-sm">Участников макс.</span>
                <span className="text-tg-accent font-extrabold text-lg">{maxParticipants}</span>
              </div>
            </div>

            <div className="bg-tg-card rounded-tg-sm p-3">
              <p className="text-tg-muted text-xs text-center">
                После создания турнир будет в статусе <span className="text-tg-text font-bold">Черновик</span>.
                Открой регистрацию и поделись кодом с участниками.
              </p>
            </div>

            {errorMsg && (
              <p className="text-red-400 text-sm text-center">{errorMsg}</p>
            )}

            <div className="flex gap-3 mt-auto">
              <button onClick={() => setStep('courts')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                ← Назад
              </button>
              <button
                onClick={() => create()}
                disabled={isPending}
                className="flex-1 bg-tg-accent text-tg-btn-text font-extrabold text-sm py-3 rounded-3xl active:opacity-70 disabled:opacity-60 flex items-center justify-center gap-2"
              >
                {isPending && <Spinner className="w-4 h-4" />}
                Создать турнир 🏆
              </button>
            </div>
          </>
        )}

      </div>
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between">
      <span className="text-tg-muted text-sm">{label}</span>
      <span className="text-tg-text text-sm font-semibold">{value}</span>
    </div>
  )
}
