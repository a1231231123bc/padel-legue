import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { courtsApi, tournamentsApi, type TournamentFormat } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'

const FORMAT_OPTIONS: { value: TournamentFormat; label: string; desc: string }[] = [
  { value: 'round_robin', label: '🔄 Круговой', desc: 'Все против всех — побеждает набравший больше очков' },
  { value: 'single_elimination', label: '⚡ Олимпийка', desc: 'Проигравший выбывает — победитель финала чемпион' },
]

// Steps: info → venue → confirm
type Step = 'info' | 'venue' | 'confirm'

export function CreateTournamentPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // Step 1 — info
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [format, setFormat] = useState<TournamentFormat>('round_robin')

  // Step 2 — venue & courts
  const [date, setDate] = useState('')
  const [startTime, setStartTime] = useState('10:00')
  const [venueSource, setVenueSource] = useState<'court' | 'custom'>('court')
  const [selectedCourtId, setSelectedCourtId] = useState<string>('')
  const [customVenueName, setCustomVenueName] = useState('')
  const [courtsCount, setCourtsCount] = useState(2)

  const [step, setStep] = useState<Step>('info')

  const { data: availableCourts, isLoading: isCourtsLoading } = useQuery({
    queryKey: ['courts', 'all-for-tournament'],
    queryFn: () => courtsApi.list(),
    staleTime: 60_000,
  })

  const selectedCourt = availableCourts?.find((c) => String(c.id) === selectedCourtId)
  const finalVenueName = venueSource === 'court'
    ? (selectedCourt?.name ?? '')
    : customVenueName.trim()

  const { mutate: create, isPending, isError, error } = useMutation({
    mutationFn: () =>
      tournamentsApi.create({
        title,
        description: description || undefined,
        format,
        date,
        start_time: startTime,
        venue_name: finalVenueName,
        courts_count: courtsCount,
      }),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      navigate(`/tournaments/${t.id}`)
    },
  })

  const maxParticipants = courtsCount * 4
  const errorMsg = isError ? (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Ошибка создания' : null

  // ── Step indicators ─────────────────────────────────────────────────────
  const steps: { key: Step; label: string }[] = [
    { key: 'info', label: 'Инфо' },
    { key: 'venue', label: 'Место' },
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
              onClick={() => setStep('venue')}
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

        {/* ── Step 2: Venue & Courts ── */}
        {step === 'venue' && (
          <>
            <div className="flex gap-3">
              <div className="flex-1">
                <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-1.5">
                  Дата *
                </label>
                <input
                  type="date"
                  value={date}
                  onChange={e => setDate(e.target.value)}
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
                  onChange={e => setStartTime(e.target.value)}
                  className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                />
              </div>
            </div>

            <div>
              <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-1.5">
                Место проведения *
              </label>
              <div className="flex gap-2 mb-2">
                <button
                  type="button"
                  onClick={() => setVenueSource('court')}
                  className={cn(
                    'flex-1 rounded-full py-1.5 text-xs font-bold',
                    venueSource === 'court' ? 'bg-tg-accent text-tg-btn-text' : 'bg-tg-card text-tg-muted'
                  )}
                >
                  Из наших кортов
                </button>
                <button
                  type="button"
                  onClick={() => setVenueSource('custom')}
                  className={cn(
                    'flex-1 rounded-full py-1.5 text-xs font-bold',
                    venueSource === 'custom' ? 'bg-tg-accent text-tg-btn-text' : 'bg-tg-card text-tg-muted'
                  )}
                >
                  Свой вариант
                </button>
              </div>

              {venueSource === 'court' ? (
                <select
                  value={selectedCourtId}
                  onChange={(e) => setSelectedCourtId(e.target.value)}
                  disabled={isCourtsLoading}
                  className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                >
                  <option value="">{isCourtsLoading ? 'Загрузка кортов...' : 'Выбери корт'}</option>
                  {availableCourts?.map((court) => (
                    <option key={court.id} value={court.id}>
                      {court.name}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  type="text"
                  value={customVenueName}
                  onChange={e => setCustomVenueName(e.target.value)}
                  placeholder="Например: Padel Club JBR"
                  className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                />
              )}
            </div>

            <div>
              <label className="text-tg-muted text-xs font-semibold uppercase tracking-wide block mb-2">
                Количество кортов *
              </label>
              <div className="flex items-center gap-4">
                <button
                  onClick={() => setCourtsCount(c => Math.max(1, c - 1))}
                  className="w-10 h-10 rounded-full bg-tg-card text-tg-text font-extrabold text-xl active:opacity-70 flex items-center justify-center"
                >
                  −
                </button>
                <span className="text-tg-accent font-extrabold text-3xl w-12 text-center">{courtsCount}</span>
                <button
                  onClick={() => setCourtsCount(c => Math.min(12, c + 1))}
                  className="w-10 h-10 rounded-full bg-tg-card text-tg-text font-extrabold text-xl active:opacity-70 flex items-center justify-center"
                >
                  +
                </button>
                <div className="ml-2">
                  <p className="text-tg-text text-sm font-bold">до {maxParticipants} уч.</p>
                  <p className="text-tg-muted text-xs">{courtsCount} × 4 игрока</p>
                </div>
              </div>
            </div>

            <div className="bg-tg-card rounded-tg-sm p-3">
              <p className="text-tg-muted text-xs text-center">
                Вы сами договариваетесь с площадкой о кортах — в приложении просто указываем место и количество
              </p>
            </div>

            <div className="flex gap-3 mt-auto">
              <button onClick={() => setStep('info')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                ← Назад
              </button>
              <button
                onClick={() => setStep('confirm')}
                disabled={!date || !finalVenueName}
                className={cn(
                  'flex-1 font-extrabold text-sm py-3 rounded-3xl',
                  date && finalVenueName ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
                )}
              >
                Проверить →
              </button>
            </div>
          </>
        )}

        {/* ── Step 3: Confirm ── */}
        {step === 'confirm' && (
          <>
            <div className="bg-tg-card rounded-tg p-4 flex flex-col gap-3">
              <p className="text-tg-muted text-xs font-semibold uppercase tracking-wide">Сводка турнира</p>
              <Row label="Название" value={title} />
              <Row label="Формат" value={format === 'round_robin' ? '🔄 Круговой' : '⚡ Олимпийка'} />
              <Row label="Дата" value={`${date} · ${startTime}`} />
              <Row label="Место" value={finalVenueName} />
              <Row label="Кортов" value={`${courtsCount} шт.`} />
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
              <button onClick={() => setStep('venue')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                ← Назад
              </button>
              <button
                onClick={() => create()}
                disabled={isPending}
                className="flex-1 bg-tg-accent text-tg-btn-text font-extrabold text-sm py-3 rounded-3xl active:opacity-70 disabled:opacity-60 flex items-center justify-center gap-2"
              >
                {isPending && <Spinner className="w-4 h-4" />}
                Создать 🏆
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
