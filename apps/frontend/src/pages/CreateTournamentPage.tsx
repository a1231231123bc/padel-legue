import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Crown, RefreshCcw, Swords, Trophy } from 'lucide-react'
import { courtsApi, tournamentsApi, type TournamentFormat } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'

const FORMAT_OPTIONS: { value: TournamentFormat; label: string; desc: string }[] = [
  {
    value: 'americano',
    label: 'Американо',
    desc: 'Индивидуальный зачёт, постоянная ротация партнёров и соперников',
  },
  {
    value: 'mexicano',
    label: 'Мексикано',
    desc: 'После каждого раунда пары перестраиваются по текущему рейтингу',
  },
  {
    value: 'king_of_court',
    label: 'Король корта',
    desc: 'Победители остаются на центральном корте, остальные ротируются',
  },
  {
    value: 'doubles_matches',
    label: 'Парные матчи',
    desc: 'Классические пары и турнирная сетка матчей между командами',
  },
]

const FORMAT_LABELS: Record<TournamentFormat, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
}

type PlayerLevel = 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'

const LEVEL_OPTIONS: PlayerLevel[] = ['D-', 'D', 'D+', 'C-', 'C', 'C+']
const LEVEL_RANK: Record<PlayerLevel, number> = {
  'D-': 0,
  'D': 1,
  'D+': 2,
  'C-': 3,
  'C': 4,
  'C+': 5,
}

type NumericSettings = Record<string, number>

const DEFAULT_FORMAT_SETTINGS: Record<TournamentFormat, NumericSettings> = {
  round_robin: { match_duration_minutes: 90, sets_to_win: 2 },
  single_elimination: { match_duration_minutes: 90 },
  americano: { points_per_match: 24, rounds: 6, match_duration_minutes: 20 },
  mexicano: { rounds: 6, round_duration_minutes: 15, rest_between_rounds_minutes: 3 },
  king_of_court: { rounds: 8, round_duration_minutes: 10, points_to_win_round: 11 },
  doubles_matches: { match_duration_minutes: 90, sets_to_win: 2 },
}

// Steps: info → venue → confirm
type Step = 'info' | 'venue' | 'confirm'

export function CreateTournamentPage() {
  const { id } = useParams<{ id?: string }>()
  const editTournamentId = Number(id)
  const isEditMode = Number.isFinite(editTournamentId) && editTournamentId > 0
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // Step 1 — info
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [format, setFormat] = useState<TournamentFormat>('americano')
  const [minLevel, setMinLevel] = useState<PlayerLevel>('D-')
  const [maxLevel, setMaxLevel] = useState<PlayerLevel>('C+')
  const [participationPriceAed, setParticipationPriceAed] = useState('')
  const [formatSettings, setFormatSettings] = useState<Record<TournamentFormat, NumericSettings>>(
    DEFAULT_FORMAT_SETTINGS,
  )

  // Step 2 — venue & courts
  const [date, setDate] = useState('')
  const [startTime, setStartTime] = useState('10:00')
  const [venueSource, setVenueSource] = useState<'court' | 'custom'>('court')
  const [selectedCourtId, setSelectedCourtId] = useState<string>('')
  const [customVenueName, setCustomVenueName] = useState('')
  const [courtsCount, setCourtsCount] = useState(2)

  const [step, setStep] = useState<Step>('info')
  const [isFormHydrated, setIsFormHydrated] = useState(false)

  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const todayLocalISO = new Date(today.getTime() - today.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
  const isPastDate = !!date && new Date(`${date}T00:00:00`).getTime() < today.getTime()

  const { data: availableCourts, isLoading: isCourtsLoading } = useQuery({
    queryKey: ['courts', 'all-for-tournament'],
    queryFn: () => courtsApi.list(),
    staleTime: 60_000,
  })
  const { data: editingTournament, isLoading: isLoadingEditingTournament } = useQuery({
    queryKey: ['tournament', editTournamentId, 'edit-form'],
    queryFn: () => tournamentsApi.get(editTournamentId),
    enabled: isEditMode,
    staleTime: 30_000,
  })

  const selectedCourt = availableCourts?.find((c) => String(c.id) === selectedCourtId)
  const finalVenueName = venueSource === 'court'
    ? (selectedCourt?.name ?? '')
    : customVenueName.trim()
  const canProceedFromVenue = !!date && !!finalVenueName && !isPastDate

  const currentSettings = formatSettings[format]
  const normalizedPriceAed = Number(participationPriceAed)
  const isPriceValid = Number.isInteger(normalizedPriceAed) && normalizedPriceAed > 0

  useEffect(() => {
    if (!isEditMode || !editingTournament || !availableCourts || isFormHydrated) return

    setTitle(editingTournament.title)
    setDescription(editingTournament.description ?? '')
    setFormat(editingTournament.format)
    setMinLevel(editingTournament.min_level as PlayerLevel)
    setMaxLevel(editingTournament.max_level as PlayerLevel)
    const price = editingTournament.format_settings?.participation_price_aed
    setParticipationPriceAed(typeof price === 'number' ? String(price) : '')

    setFormatSettings((prev) => ({
      ...prev,
      [editingTournament.format]: {
        ...prev[editingTournament.format],
        ...Object.fromEntries(
          Object.entries(editingTournament.format_settings ?? {}).map(([k, v]) => [k, Number(v)])
            .filter(([, v]) => Number.isFinite(v)),
        ),
      },
    }))

    setDate(editingTournament.date)
    setStartTime(editingTournament.start_time.slice(0, 5))
    setCourtsCount(editingTournament.courts_count)

    const matchedCourt = availableCourts.find(
      (court) => court.name.trim().toLowerCase() === editingTournament.venue_name.trim().toLowerCase(),
    )
    if (matchedCourt) {
      setVenueSource('court')
      setSelectedCourtId(String(matchedCourt.id))
      setCustomVenueName('')
    } else {
      setVenueSource('custom')
      setCustomVenueName(editingTournament.venue_name)
      setSelectedCourtId('')
    }

    setIsFormHydrated(true)
  }, [isEditMode, editingTournament, availableCourts, isFormHydrated])

  const { mutate: saveTournament, isPending, isError, error } = useMutation({
    mutationFn: () =>
      (isEditMode
        ? tournamentsApi.update(editTournamentId, {
          title,
          description: description || undefined,
          format,
          format_settings: {
            ...currentSettings,
            participation_price_aed: normalizedPriceAed,
          },
          date,
          start_time: startTime,
          venue_name: finalVenueName,
          courts_count: courtsCount,
          min_level: minLevel,
          max_level: maxLevel,
        })
        : tournamentsApi.create({
          title,
          description: description || undefined,
          format,
          format_settings: {
            ...currentSettings,
            participation_price_aed: normalizedPriceAed,
          },
          date,
          start_time: startTime,
          venue_name: finalVenueName,
          courts_count: courtsCount,
          min_level: minLevel,
          max_level: maxLevel,
        })),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      queryClient.invalidateQueries({ queryKey: ['tournament', t.id] })
      navigate(`/tournaments/${t.id}`)
    },
  })

  const maxParticipants = courtsCount * 4
  const errorMsg = isError ? (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? 'Ошибка сохранения' : null

  function updateSetting(key: string, value: number) {
    setFormatSettings((prev) => ({
      ...prev,
      [format]: {
        ...prev[format],
        [key]: value,
      },
    }))
  }

  function handleMinLevelChange(nextLevel: PlayerLevel) {
    setMinLevel(nextLevel)
    if (LEVEL_RANK[nextLevel] > LEVEL_RANK[maxLevel]) {
      setMaxLevel(nextLevel)
    }
  }

  function handleMaxLevelChange(nextLevel: PlayerLevel) {
    setMaxLevel(nextLevel)
    if (LEVEL_RANK[nextLevel] < LEVEL_RANK[minLevel]) {
      setMinLevel(nextLevel)
    }
  }

  // ── Step indicators ─────────────────────────────────────────────────────
  const steps: { key: Step; label: string }[] = [
    { key: 'info', label: 'Инфо' },
    { key: 'venue', label: 'Место' },
    { key: 'confirm', label: 'Готово' },
  ]
  const stepIdx = steps.findIndex(s => s.key === step)

  if (isEditMode && isLoadingEditingTournament) {
    return (
      <div className="flex flex-col min-h-full">
        <PageHeader title="Редактирование турнира" backTo={`/tournaments/${editTournamentId}`} />
        <div className="flex-1 flex items-center justify-center">
          <Spinner className="w-6 h-6" />
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col min-h-full">
      <PageHeader title={isEditMode ? 'Редактирование турнира' : 'Новый турнир'} backTo={isEditMode ? `/tournaments/${editTournamentId}` : '/tournaments'} />

      <div className="px-4 pb-4">
        <p className="ui-text-secondary">Заполни шаги по порядку: информация, место, подтверждение</p>
      </div>

      {/* Step tabs */}
      <div className="px-4 mb-4">
        <div className="flex items-center gap-5">
          {steps.map((s, i) => (
            <button
              key={s.key}
              type="button"
              onClick={() => {
                if (i <= stepIdx) setStep(s.key)
              }}
              className={cn(
                'text-base font-semibold pb-1 border-b-2 transition-colors',
                i === stepIdx
                  ? 'text-tg-accent border-tg-accent'
                  : 'text-tg-text/70 border-transparent',
                i > stepIdx && 'opacity-60 cursor-not-allowed',
              )}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-4 flex flex-col gap-4 flex-1 pb-6">

        {/* ── Step 1: Info ── */}
        {step === 'info' && (
          <>
            <div className="bg-tg-card border border-tg-border rounded-tg p-4 ui-stack-4">
              <div>
                <label className="ui-label block mb-1.5">
                  Название *
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={e => setTitle(e.target.value)}
                  placeholder="Летний кубок по падел"
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                />
              </div>

              <div>
                <label className="ui-label block mb-1.5">
                  Описание
                </label>
                <textarea
                  value={description}
                  onChange={e => setDescription(e.target.value)}
                  placeholder="Правила, призы, дресс-код..."
                  rows={3}
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors resize-none"
                />
              </div>

              <div>
                <label className="ui-label block mb-2">
                  Формат *
                </label>
                <select
                  value={format}
                  onChange={(e) => setFormat(e.target.value as TournamentFormat)}
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                >
                  {FORMAT_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                <p className="ui-text-secondary mt-2">
                  <span className="inline-flex items-center gap-1.5">
                    <FormatIcon format={format} />
                    {FORMAT_OPTIONS.find((opt) => opt.value === format)?.desc}
                  </span>
                </p>
              </div>
            </div>

            <div className="bg-tg-card border border-tg-border rounded-tg p-4 ui-stack-4">
              <div>
                <p className="ui-label mb-2">Уровни участников</p>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-tg-muted text-[11px] mb-1 block">От</label>
                    <select
                      value={minLevel}
                      onChange={(e) => handleMinLevelChange(e.target.value as PlayerLevel)}
                      className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                    >
                      {LEVEL_OPTIONS.map((level) => (
                        <option key={level} value={level}>{level}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-tg-muted text-[11px] mb-1 block">До</label>
                    <select
                      value={maxLevel}
                      onChange={(e) => handleMaxLevelChange(e.target.value as PlayerLevel)}
                      className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                    >
                      {LEVEL_OPTIONS.map((level) => (
                        <option key={level} value={level}>{level}</option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>

              <div>
                <label className="ui-label block mb-1.5">
                  Цена участия (AED) *
                </label>
                <div className="relative">
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={participationPriceAed}
                    onChange={(e) => setParticipationPriceAed(e.target.value)}
                    placeholder="Например: 120"
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 pr-14 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                  />
                  <span className="absolute right-3 top-1/2 -translate-y-1/2 ui-text-secondary font-semibold">AED</span>
                </div>
                {!isPriceValid && participationPriceAed.trim().length > 0 && (
                  <p className="text-red-400 text-xs mt-1">Укажи цену больше 0 AED</p>
                )}
              </div>

              <div className="border-t border-[rgba(142,142,147,0.3)] pt-3">
                <p className="ui-label mb-2">Настройки формата</p>

                {format === 'americano' && (
                  <div className="grid grid-cols-1 gap-2">
                    <SettingField label="Очков за матч" value={currentSettings.points_per_match} min={8} max={40} onChange={(v) => updateSetting('points_per_match', v)} />
                    <SettingField label="Раундов" value={currentSettings.rounds} min={1} max={20} onChange={(v) => updateSetting('rounds', v)} />
                    <SettingField label="Длительность матча (мин)" value={currentSettings.match_duration_minutes} min={10} max={60} onChange={(v) => updateSetting('match_duration_minutes', v)} />
                  </div>
                )}

                {format === 'mexicano' && (
                  <div className="grid grid-cols-1 gap-2">
                    <SettingField label="Раундов" value={currentSettings.rounds} min={2} max={30} onChange={(v) => updateSetting('rounds', v)} />
                    <SettingField label="Длительность раунда (мин)" value={currentSettings.round_duration_minutes} min={5} max={45} onChange={(v) => updateSetting('round_duration_minutes', v)} />
                    <SettingField label="Пауза между раундами (мин)" value={currentSettings.rest_between_rounds_minutes} min={0} max={20} onChange={(v) => updateSetting('rest_between_rounds_minutes', v)} />
                  </div>
                )}

                {format === 'king_of_court' && (
                  <div className="grid grid-cols-1 gap-2">
                    <SettingField label="Раундов" value={currentSettings.rounds} min={3} max={40} onChange={(v) => updateSetting('rounds', v)} />
                    <SettingField label="Длительность раунда (мин)" value={currentSettings.round_duration_minutes} min={5} max={30} onChange={(v) => updateSetting('round_duration_minutes', v)} />
                    <SettingField label="Очки до победы в раунде" value={currentSettings.points_to_win_round} min={1} max={21} onChange={(v) => updateSetting('points_to_win_round', v)} />
                  </div>
                )}

                {format === 'doubles_matches' && (
                  <div className="grid grid-cols-1 gap-2">
                    <SettingField label="Длительность матча (мин)" value={currentSettings.match_duration_minutes} min={20} max={180} onChange={(v) => updateSetting('match_duration_minutes', v)} />
                    <SettingField label="Сетов до победы" value={currentSettings.sets_to_win} min={1} max={3} onChange={(v) => updateSetting('sets_to_win', v)} />
                  </div>
                )}
              </div>
            </div>

            <button
              onClick={() => setStep('venue')}
              disabled={!title.trim() || !isPriceValid}
              className={cn(
                'w-full font-extrabold text-[15px] py-3.5 rounded-3xl mt-auto',
                title.trim() && isPriceValid ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
              )}
            >
              <span className="inline-flex items-center gap-1.5">
                Далее
                <ArrowRight className="h-4 w-4" strokeWidth={2} />
              </span>
            </button>
          </>
        )}

        {/* ── Step 2: Venue & Courts ── */}
        {step === 'venue' && (
          <>
            <div className="bg-tg-card border border-tg-border rounded-tg p-4 ui-stack-4">
              <div className="flex gap-3">
                <div className="flex-1">
                  <label className="ui-label block mb-1.5">
                    Дата *
                  </label>
                  <input
                    type="date"
                    value={date}
                    onChange={e => setDate(e.target.value)}
                    min={todayLocalISO}
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                  />
                </div>
                <div className="w-28">
                  <label className="ui-label block mb-1.5">
                    Время
                  </label>
                  <input
                    type="time"
                    value={startTime}
                    onChange={e => setStartTime(e.target.value)}
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                  />
                </div>
              </div>

              <div>
                <label className="ui-label block mb-1.5">
                  Место проведения *
                </label>
                <div className="flex items-center gap-5 mb-2">
                  <button
                    type="button"
                    onClick={() => setVenueSource('court')}
                    className={cn(
                      'text-sm font-semibold pb-1 border-b-2 transition-colors',
                      venueSource === 'court'
                        ? 'text-tg-accent border-tg-accent'
                        : 'text-tg-text/70 border-transparent',
                    )}
                  >
                    Из наших кортов
                  </button>
                  <button
                    type="button"
                    onClick={() => setVenueSource('custom')}
                    className={cn(
                      'text-sm font-semibold pb-1 border-b-2 transition-colors',
                      venueSource === 'custom'
                        ? 'text-tg-accent border-tg-accent'
                        : 'text-tg-text/70 border-transparent',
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
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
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
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                  />
                )}
              </div>

              <div>
                <label className="ui-label block mb-2">
                  Количество кортов *
                </label>
                <div className="flex items-center gap-4">
                  <button
                    onClick={() => setCourtsCount(c => Math.max(1, c - 1))}
                    className="w-10 h-10 rounded-full bg-tg-secondary border border-tg-border text-tg-text font-extrabold text-xl active:opacity-70 flex items-center justify-center"
                  >
                    −
                  </button>
                  <span className="text-tg-accent font-extrabold text-3xl w-12 text-center">{courtsCount}</span>
                  <button
                    onClick={() => setCourtsCount(c => Math.min(12, c + 1))}
                    className="w-10 h-10 rounded-full bg-tg-secondary border border-tg-border text-tg-text font-extrabold text-xl active:opacity-70 flex items-center justify-center"
                  >
                    +
                  </button>
                  <div className="ml-2">
                    <p className="ui-body-strong">до {maxParticipants} уч.</p>
                    <p className="ui-text-secondary">{courtsCount} × 4 игрока</p>
                  </div>
                </div>
              </div>

              <div className="bg-tg-secondary rounded-tg-sm p-3 border border-tg-border">
                <p className="ui-text-secondary text-center">
                  Вы сами договариваетесь с площадкой о кортах — в приложении просто указываем место и количество
                </p>
              </div>
            </div>

            {isPastDate && (
              <p className="text-red-400 text-sm text-center">Нельзя выбрать прошедшую дату</p>
            )}

            <div className="flex gap-3 mt-auto">
              <button onClick={() => setStep('info')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                <span className="inline-flex items-center gap-1.5">
                  <ArrowLeft className="h-4 w-4" strokeWidth={2} />
                  Назад
                </span>
              </button>
              <button
                onClick={() => setStep('confirm')}
                disabled={!canProceedFromVenue}
                className={cn(
                  'flex-1 font-extrabold text-sm py-3 rounded-3xl',
                  canProceedFromVenue ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
                )}
              >
                <span className="inline-flex items-center gap-1.5">
                  Проверить
                  <ArrowRight className="h-4 w-4" strokeWidth={2} />
                </span>
              </button>
            </div>
          </>
        )}

        {/* ── Step 3: Confirm ── */}
        {step === 'confirm' && (
          <>
            <div className="bg-tg-card border border-tg-border rounded-tg p-4 flex flex-col gap-3">
              <p className="ui-label">Сводка турнира</p>
              <Row label="Название" value={title} />
              <Row label="Формат" value={FORMAT_LABELS[format]} />
              <Row label="Уровни" value={`${minLevel} - ${maxLevel}`} />
              <Row label="Цена участия" value={`${normalizedPriceAed} AED`} />
              <Row label="Дата" value={`${date} · ${startTime}`} />
              <Row label="Место" value={finalVenueName} />
              <Row label="Кортов" value={`${courtsCount} шт.`} />
              <div className="border-t border-tg-border pt-3 flex justify-between">
                <span className="text-tg-muted text-sm">Участников макс.</span>
                <span className="text-tg-accent font-extrabold text-lg">{maxParticipants}</span>
              </div>
            </div>

            <div className="bg-tg-card border border-tg-border rounded-tg-sm p-3">
              <p className="ui-text-secondary text-center">
                После создания турнир будет в статусе <span className="text-tg-text font-bold">Черновик</span>.
                Открой регистрацию и поделись кодом с участниками.
              </p>
            </div>

            {errorMsg && (
              <p className="text-red-400 text-sm text-center">{errorMsg}</p>
            )}

            <div className="flex gap-3 mt-auto">
              <button onClick={() => setStep('venue')} className="flex-1 bg-tg-card text-tg-muted font-bold text-sm py-3 rounded-3xl active:opacity-70">
                <span className="inline-flex items-center gap-1.5">
                  <ArrowLeft className="h-4 w-4" strokeWidth={2} />
                  Назад
                </span>
              </button>
              <button
                onClick={() => {
                  if (isPastDate) return
                  saveTournament()
                }}
                disabled={isPending || isPastDate || !isPriceValid}
                className="flex-1 bg-tg-accent text-tg-btn-text font-extrabold text-sm py-3 rounded-3xl active:opacity-70 disabled:opacity-60 flex items-center justify-center gap-2"
              >
                {isPending && <Spinner className="w-4 h-4" />}
                <span className="inline-flex items-center gap-1.5">
                  {isEditMode ? 'Сохранить' : 'Создать'}
                  <Trophy className="h-4 w-4" strokeWidth={2} />
                </span>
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

function SettingField({
  label,
  value,
  min,
  max,
  onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  onChange: (value: number) => void
}) {
  return (
    <label className="flex items-center justify-between gap-3 text-sm">
      <span className="text-tg-muted">{label}</span>
      <input
        type="number"
        value={value}
        min={min}
        max={max}
        onChange={(e) => onChange(Number(e.target.value || min))}
        className="w-24 bg-tg-secondary border border-tg-border rounded-tg-sm px-2 py-1 text-right text-tg-text outline-none focus:border-tg-accent/50 transition-colors"
      />
    </label>
  )
}

function FormatIcon({ format }: { format: TournamentFormat }) {
  if (format === 'king_of_court') {
    return <Crown className="w-4 h-4" strokeWidth={2} />
  }
  if (format === 'doubles_matches') {
    return <Swords className="w-4 h-4" strokeWidth={2} />
  }
  return <RefreshCcw className="w-4 h-4" strokeWidth={2} />
}
