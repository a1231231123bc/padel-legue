import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Trophy } from 'lucide-react'
import { courtsApi, tournamentsApi, type TournamentCreate, type TournamentFormat } from '@/lib/api'
import { paymentsApiClient } from '@/lib/api/payments'
import { PageHeader } from '@/components/ui/PageHeader'
import { Spinner } from '@/components/ui/Spinner'
import { cn, formatDate } from '@/lib/utils'
import { PaymentLinkField } from '@/components/tournaments/PaymentLinkField'
import { isPaymentLink } from '@/lib/paymentLink'
import { AnnouncementImageField } from '@/components/tournaments/AnnouncementImageField'
import { isBloom } from '@/lib/theme'
import { defaultRefundHours, MixedPairsOption, RefundDeadlineOption, ScoreEntryOption, readBloomOptions, readRounds, RoundsOption, settingsForFormat, type ScoreEntry } from '@/components/bloom/TournamentOptions'
import { tr } from '@/i18n'

// Bloom Padel offers only the formats its players know (+ «Король корта»).
const BLOOM_FORMATS: TournamentFormat[] = ['americano', 'mexicano', 'king_of_court', 'round_robin']
const DEFAULT_FORMAT: TournamentFormat = isBloom ? 'americano' : 'social_games'

type FormatOption = {
  value: TournamentFormat
  label: string
  blurb: string
}

const FORMAT_OPTIONS: FormatOption[] = [
  { value: 'social_games', label: 'Social Games', blurb: 'Без партнёров, миксы каждый раунд' },
  { value: 'americano', label: 'Американо', blurb: 'Каждый с каждым, очки по сетам' },
  { value: 'mexicano', label: 'Мексикано', blurb: 'Партнёры по рейтингу раунда' },
  { value: 'king_of_court', label: 'Король корта', blurb: 'Победитель идёт наверх' },
  { value: 'round_robin', label: 'Круговой', blurb: 'Каждая пара против каждой' },
  { value: 'single_elimination', label: 'Олимпийка', blurb: 'Плей-офф на вылет' },
  { value: 'doubles_matches', label: 'Парные матчи', blurb: 'Фиксированные пары, серия матчей' },
  { value: 'escalera', label: 'Escalera', blurb: '16 игроков · 8 пар · 4 корта' },
]

const ESCALERA_COURTS = 4
const ESCALERA_PLAYERS = 16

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

// Same limit as on the server
const ANNOUNCEMENT_MAX_LENGTH = 1500
const LAST_ZIINA = 'last_ziina_account'

// Steps: info → venue → confirm
type Step = 'info' | 'venue' | 'confirm'

export function CreateTournamentPage() {
  const { id } = useParams<{ id?: string }>()
  const editTournamentId = Number(id)
  const isEditMode = Number.isFinite(editTournamentId) && editTournamentId > 0
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  // Step 1 — info
  const [format, setFormat] = useState<TournamentFormat>(DEFAULT_FORMAT)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [minLevel, setMinLevel] = useState<PlayerLevel>('D-')
  const [maxLevel, setMaxLevel] = useState<PlayerLevel>('C+')
  const [participationPriceAed, setParticipationPriceAed] = useState('')
  // Bloom-only options (stored in format_settings)
  const [mixedPairs, setMixedPairs] = useState(false)
  const [paymentLink, setPaymentLink] = useState('')
  // Asked only when the club has more than one Ziina account.
  const { data: ziinaAccounts = [] } = useQuery({
    queryKey: ['ziina-accounts'],
    queryFn: paymentsApiClient.ziinaAccounts,
    staleTime: 5 * 60_000,
  })
  const [chosenZiina, setChosenZiina] = useState<number | null>(() => Number(localStorage.getItem(LAST_ZIINA)) || null)
  const ziina = ziinaAccounts.find((a) => a.no === chosenZiina) ?? ziinaAccounts[0]
  const [scoreEntry, setScoreEntry] = useState<ScoreEntry>('participants')
  const [refundHours, setRefundHours] = useState<number | null>(null)

  // Organizer's own group announcement; null = the standard text
  const [customAnnouncement, setCustomAnnouncement] = useState<string | null>(null)
  const [announcementImage, setAnnouncementImage] = useState<string | null>(null)
  const [isImageUploading, setIsImageUploading] = useState(false)
  const [rounds, setRounds] = useState<number | null>(() => readRounds(DEFAULT_FORMAT, null))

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
  // No courts in the catalogue (e.g. the Bloom instance): only a custom venue is possible.
  const hasNoCourts = !isCourtsLoading && (availableCourts?.length ?? 0) === 0
  useEffect(() => {
    if (hasNoCourts) setVenueSource('custom')
  }, [hasNoCourts])
  const { data: editingTournament, isLoading: isLoadingEditingTournament } = useQuery({
    queryKey: ['tournament', editTournamentId, 'edit-form'],
    queryFn: () => tournamentsApi.get(editTournamentId),
    enabled: isEditMode,
    // The form is filled once, so it must never start from an old copy.
    gcTime: 0,
  })

  const selectedCourt = availableCourts?.find((c) => String(c.id) === selectedCourtId)
  const finalVenueName = venueSource === 'court'
    ? (selectedCourt?.name ?? '')
    : customVenueName.trim()
  const canProceedFromVenue = !!date && !!finalVenueName && !isPastDate

  const normalizedPriceAed = Number(participationPriceAed)
  const isPriceValid = Number.isInteger(normalizedPriceAed) && normalizedPriceAed > 0
  const isLinkValid = !paymentLink || isPaymentLink(paymentLink)
  // In a split game each group has its own format, set on «Запуск турнира».
  const isFormatLocked = (editingTournament?.level_groups?.length ?? 0) > 0
  const isEscalera = format === 'escalera'
  const effectiveCourtsCount = isEscalera ? ESCALERA_COURTS : courtsCount

  function handleFormatChange(nextFormat: TournamentFormat) {
    if (isFormatLocked) return
    setFormat(nextFormat)
    // Back to the saved format: its saved rounds come back too.
    setRounds(readRounds(nextFormat, nextFormat === editingTournament?.format ? editingTournament.format_settings : null))
    if (nextFormat === 'escalera' && courtsCount < ESCALERA_COURTS) {
      setCourtsCount(ESCALERA_COURTS)
    }
  }

  useEffect(() => {
    if (!isEditMode || !editingTournament || !availableCourts || isFormHydrated) return

    setFormat(editingTournament.format)
    setTitle(editingTournament.title)
    setDescription(editingTournament.description ?? '')
    setMinLevel(editingTournament.min_level as PlayerLevel)
    setMaxLevel(editingTournament.max_level as PlayerLevel)
    const price = editingTournament.format_settings?.participation_price_aed
    setParticipationPriceAed(typeof price === 'number' ? String(price) : '')
    const savedLink = editingTournament.format_settings?.payment_link
    setPaymentLink(typeof savedLink === 'string' ? savedLink : '')
    setChosenZiina(Number(editingTournament.format_settings?.ziina_account) || 1)
    const savedAnnouncement = editingTournament.format_settings?.announcement_text
    setCustomAnnouncement(typeof savedAnnouncement === 'string' && savedAnnouncement ? savedAnnouncement : null)
    const savedImage = editingTournament.format_settings?.announcement_image
    setAnnouncementImage(typeof savedImage === 'string' && savedImage ? savedImage : null)
    if (isBloom) {
      const opts = readBloomOptions(editingTournament.format_settings)
      setMixedPairs(opts.mixedPairs)
      setScoreEntry(opts.scoreEntry)
      setRefundHours(opts.refundHours)
      setRounds(readRounds(editingTournament.format, editingTournament.format_settings))
    }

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

  function buildFormatSettings(): Record<string, number | string | boolean> {
    const announcement_text = customAnnouncement?.trim() ?? ''
    // With one account nothing changes: an earlier choice stays with the game.
    const ziinaNo = ziinaAccounts.length > 1 ? ziina?.no : editingTournament?.format_settings?.ziina_account
    const ziina_account: Record<string, number | string | boolean> = ziinaNo ? { ziina_account: ziinaNo } : {}
    if (!isBloom) return { ...ziina_account, payment_link: paymentLink, participation_price_aed: normalizedPriceAed, announcement_text, announcement_image: announcementImage ?? '' }
    // Keep the tournament's other settings when editing.
    const saved = editingTournament?.format_settings ?? {}
    return {
      ...(format === editingTournament?.format ? saved : settingsForFormat(format, saved)),
      ...ziina_account,
      payment_link: paymentLink,
      participation_price_aed: normalizedPriceAed,
      mixed_pairs: mixedPairs,
      score_entry: scoreEntry,
      ...(refundHours !== null ? { refund_deadline_hours: refundHours } : {}),
      announcement_text,
      announcement_image: announcementImage ?? '',
      ...(rounds != null ? { rounds } : {}),
    }
  }

  function buildPayload(): TournamentCreate {
    return {
      title,
      description: description || undefined,
      format,
      format_settings: buildFormatSettings(),
      date,
      start_time: startTime,
      venue_name: finalVenueName,
      courts_count: effectiveCourtsCount,
      min_level: minLevel,
      max_level: maxLevel,
    }
  }

  // Standard announcement for the current settings. Until the organizer edits
  // it, nothing is stored and the announcement follows the tournament's data.
  const { data: standardAnnouncement } = useQuery({
    queryKey: ['announcement-text', title, description, date, startTime, finalVenueName, minLevel, maxLevel, participationPriceAed],
    queryFn: () => tournamentsApi.announcementText(buildPayload()),
    enabled: step === 'confirm',
  })
  const announcement = customAnnouncement ?? standardAnnouncement ?? ''

  const { mutate: saveTournament, isPending, isError, error } = useMutation({
    mutationFn: () =>
      isEditMode
        ? tournamentsApi.update(editTournamentId, buildPayload())
        : tournamentsApi.create(buildPayload()),
    onSuccess: (t) => {
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      queryClient.invalidateQueries({ queryKey: ['tournament', t.id] })
      // The game's own pages keep it under the id from the address, a string.
      queryClient.invalidateQueries({ queryKey: ['tournament', String(t.id)] })
      navigate(`/tournaments/${t.id}`)
    },
  })

  const maxParticipants = isEscalera ? ESCALERA_PLAYERS : courtsCount * 4
  const selectedFormatOption = FORMAT_OPTIONS.find((opt) => opt.value === format)
  const errorMsg = isError ? (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? tr('Ошибка сохранения') : null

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
  const steps: { key: Step; label: string; caption: string }[] = [
    { key: 'info', label: tr('Инфо'), caption: tr('Название, уровни и цена участия') },
    { key: 'venue', label: tr('Место'), caption: tr('Когда, где и сколько кортов') },
    { key: 'confirm', label: tr('Итог'), caption: tr('Проверь сводку и опубликуй турнир') },
  ]
  const stepIdx = steps.findIndex(s => s.key === step)
  const currentStep = steps[stepIdx]

  if (isEditMode && isLoadingEditingTournament) {
    return (
      <div className="flex flex-col min-h-full">
        <PageHeader title={tr('Редактирование турнира')} backTo={`/tournaments/${editTournamentId}`} />
        <div className="flex-1 flex items-center justify-center">
          <Spinner className="w-6 h-6" />
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col min-h-full">
      <PageHeader title={isEditMode ? tr('Редактирование турнира') : tr('Новый турнир')} backTo={isEditMode ? `/tournaments/${editTournamentId}` : '/tournaments'} />

      {/* Step tabs */}
      <div className="px-4 mb-3">
        <div className="flex items-stretch gap-2">
          {steps.map((s, i) => {
            const isActive = i === stepIdx
            const isDone = i < stepIdx
            const isLocked = i > stepIdx
            return (
              <button
                key={s.key}
                type="button"
                onClick={() => {
                  if (i <= stepIdx) setStep(s.key)
                }}
                disabled={isLocked}
                className={cn(
                  'flex-1 min-w-0 flex items-center justify-center gap-1.5 text-sm font-semibold pb-1.5 border-b-2 transition-colors',
                  isActive && 'text-tg-accent border-tg-accent',
                  isDone && 'text-tg-text/85 border-tg-text/30',
                  isLocked && 'text-tg-muted border-transparent opacity-60 cursor-not-allowed',
                )}
              >
                <span
                  className={cn(
                    'inline-flex items-center justify-center w-5 h-5 rounded-full text-[11px] font-bold flex-shrink-0',
                    isActive && 'bg-tg-accent text-tg-btn-text',
                    isDone && 'bg-tg-accent/15 text-tg-accent',
                    isLocked && 'bg-tg-card text-tg-muted',
                  )}
                >
                  {i + 1}
                </span>
                <span className="truncate">{s.label}</span>
              </button>
            )
          })}
        </div>
        {currentStep && (
          <p className="ui-text-secondary mt-2.5">{currentStep.caption}</p>
        )}
      </div>

      <div className="px-4 flex flex-col gap-4 flex-1 pb-6">

        {/* ── Step 1: Info ── */}
        {step === 'info' && (
          <>
            <div>
              <label className="ui-label block mb-2">
                {tr('Формат турнира *')}
              </label>
              <div className="grid grid-cols-2 gap-2">
                {FORMAT_OPTIONS.filter((opt) => !isBloom || BLOOM_FORMATS.includes(opt.value) || opt.value === format).map((opt) => {
                  const isSelected = opt.value === format
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => handleFormatChange(opt.value)}
                      disabled={isFormatLocked}
                      className={cn(
                        'text-left rounded-tg-sm border px-3 py-2.5 transition-colors',
                        isSelected
                          ? 'bg-tg-accent/10 border-tg-accent'
                          : 'bg-tg-secondary border-tg-border active:bg-tg-card',
                        isFormatLocked && !isSelected && 'opacity-40 cursor-not-allowed',
                      )}
                    >
                      <p
                        className={cn(
                          'text-sm font-bold leading-tight',
                          isSelected ? 'text-tg-accent' : 'text-tg-text',
                        )}
                      >
                        {tr(opt.label)}
                      </p>
                      <p className="text-[11px] text-tg-muted mt-0.5 leading-snug">{tr(opt.blurb)}</p>
                    </button>
                  )
                })}
              </div>
              {isFormatLocked && (
                <p className="text-tg-muted text-[11px] mt-1.5">{tr('Игроки разбиты на группы. Формат каждой группы меняется на экране «Запуск турнира»')}</p>
              )}
            </div>

            <div className="ui-stack-4 border-t border-[rgba(142,142,147,0.3)] pt-4">
              <div>
                <label className="ui-label block mb-1.5">
                  {tr('Название *')}
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={e => setTitle(e.target.value)}
                  placeholder={tr('Летний кубок по падел')}
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                />
              </div>

              <div>
                <label className="ui-label block mb-1.5">
                  {tr('Описание')}
                </label>
                <textarea
                  value={description}
                  onChange={e => setDescription(e.target.value)}
                  placeholder={tr('Правила, призы, дресс-код...')}
                  rows={3}
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors resize-none"
                />
              </div>

            </div>

            <div className="ui-stack-4 border-t border-[rgba(142,142,147,0.3)] pt-4">
              <div>
                <p className="ui-label mb-2">{tr('Уровни участников')}</p>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="text-tg-muted text-[11px] mb-1 block">{tr('От')}</label>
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
                    <label className="text-tg-muted text-[11px] mb-1 block">{tr('До')}</label>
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
                  {tr('Цена участия (AED) *')}
                </label>
                <div className="relative">
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={participationPriceAed}
                    onChange={(e) => setParticipationPriceAed(e.target.value)}
                    placeholder={tr('Например: 120')}
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 pr-14 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                  />
                  <span className="absolute right-3 top-1/2 -translate-y-1/2 ui-text-secondary font-semibold">AED</span>
                </div>
                {!isPriceValid && participationPriceAed.trim().length > 0 && (
                  <p className="text-red-400 text-xs mt-1">{tr('Укажи цену больше 0 AED')}</p>
                )}
              </div>

              <PaymentLinkField value={paymentLink} onChange={setPaymentLink} />

              {ziinaAccounts.length > 1 && (
                <div role="radiogroup" aria-label={tr('Куда приходит оплата картой')}>
                  <p className="ui-label block mb-1.5">{tr('Куда приходит оплата картой')}</p>
                  <div className="grid grid-cols-2 gap-2">
                    {ziinaAccounts.map((a) => (
                      <button
                        key={a.no}
                        type="button"
                        role="radio"
                        aria-checked={a.no === ziina?.no}
                        onClick={() => {
                          setChosenZiina(a.no)
                          localStorage.setItem(LAST_ZIINA, String(a.no))
                        }}
                        className={cn(
                          'min-h-11 rounded-tg-sm border px-3 py-2.5 text-sm font-semibold break-words',
                          a.no === ziina?.no
                            ? 'border-tg-accent bg-tg-accent text-tg-btn-text'
                            : 'border-tg-border bg-tg-secondary text-tg-text',
                        )}
                      >
                        {a.title}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {isBloom && (
                <>
                  {rounds != null && <RoundsOption format={format} value={rounds} onChange={setRounds} />}
                  <MixedPairsOption value={mixedPairs} onChange={setMixedPairs} />
                  <ScoreEntryOption value={scoreEntry} onChange={setScoreEntry} />
                </>
              )}

            </div>

            <button
              onClick={() => setStep('venue')}
              disabled={!title.trim() || !isPriceValid || !isLinkValid}
              className={cn(
                'w-full font-extrabold text-[15px] py-3.5 rounded-3xl mt-auto inline-flex items-center justify-center gap-1.5',
                title.trim() && isPriceValid && isLinkValid ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
              )}
            >
              {tr('Далее')}
              <ArrowRight className="h-4 w-4" strokeWidth={2} />
            </button>
          </>
        )}

        {/* ── Step 2: Venue & Courts ── */}
        {step === 'venue' && (
          <>
            <div className="ui-stack-3 w-full">
              <div>
                <p className="ui-label mb-1.5">{tr('Дата и время *')}</p>
                <div className="flex gap-2 min-w-0">
                  <input
                    type="date"
                    value={date}
                    onChange={e => setDate(e.target.value)}
                    min={todayLocalISO}
                    aria-label={tr('Дата')}
                    className="flex-1 min-w-0 bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors [&::-webkit-date-and-time-value]:text-left"
                  />
                  <input
                    type="time"
                    value={startTime}
                    onChange={e => setStartTime(e.target.value)}
                    aria-label={tr('Время')}
                    className="flex-shrink-0 w-[140px] bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors [&::-webkit-date-and-time-value]:text-left"
                  />
                </div>
              </div>

              <div className="border-t border-[rgba(142,142,147,0.3)] pt-3 w-full">
                <label className="ui-label block mb-1.5">
                  {tr('Место проведения *')}
                </label>
                <div className={cn('flex items-center gap-5 mb-2', hasNoCourts && 'hidden')}>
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
                    {tr('Из наших кортов')}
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
                    {tr('Свой вариант')}
                  </button>
                </div>

                {venueSource === 'court' ? (
                  <select
                    value={selectedCourtId}
                    onChange={(e) => setSelectedCourtId(e.target.value)}
                    disabled={isCourtsLoading}
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                  >
                    <option value="">{isCourtsLoading ? tr('Загрузка кортов...') : tr('Выбери корт')}</option>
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
                    placeholder={tr('Например: Padel Club JBR')}
                    className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
                  />
                )}
              </div>

              <div className="border-t border-[rgba(142,142,147,0.3)] pt-3">
                <label className="ui-label block mb-2">
                  {tr('Количество кортов *')}
                </label>
                <div className="flex items-center gap-4">
                  <button
                    onClick={() => setCourtsCount(c => Math.max(1, c - 1))}
                    disabled={isEscalera}
                    className="w-10 h-10 rounded-full bg-tg-secondary border border-tg-border text-tg-text font-extrabold text-xl active:opacity-70 flex items-center justify-center disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    −
                  </button>
                  <span className="text-tg-accent font-extrabold text-3xl w-12 text-center">{effectiveCourtsCount}</span>
                  <button
                    onClick={() => setCourtsCount(c => Math.min(12, c + 1))}
                    disabled={isEscalera}
                    className="w-10 h-10 rounded-full bg-tg-secondary border border-tg-border text-tg-text font-extrabold text-xl active:opacity-70 flex items-center justify-center disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    +
                  </button>
                  <div className="ml-2">
                    <p className="ui-body-strong">{isEscalera ? tr('Ровно') : tr('до')} {maxParticipants} {tr('уч.')}</p>
                    <p className="ui-text-secondary">{isEscalera ? tr('4 корта × 4 игрока') : `${courtsCount} × ${tr('4 игрока')}`}</p>
                  </div>
                </div>
                {isEscalera && (
                  <p className="text-tg-muted text-[11px] mt-2">{tr('Формат Escalera требует ровно 16 игроков и 4 корта')}</p>
                )}
              </div>

              {isBloom && (
                <RefundDeadlineOption hours={refundHours} startTime={startTime} onChange={setRefundHours} />
              )}
            </div>

            {isPastDate && (
              <p className="text-red-400 text-sm text-center">{tr('Нельзя выбрать прошедшую дату')}</p>
            )}

            <div className="flex gap-3 mt-auto w-full">
              <button
                onClick={() => setStep('info')}
                className="flex-1 bg-transparent border border-tg-border text-tg-text/90 font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 inline-flex items-center justify-center gap-1.5"
              >
                <ArrowLeft className="h-4 w-4" strokeWidth={2} />
                {tr('Назад')}
              </button>
              <button
                onClick={() => setStep('confirm')}
                disabled={!canProceedFromVenue}
                className={cn(
                  'flex-1 font-extrabold text-[15px] py-3.5 rounded-3xl inline-flex items-center justify-center gap-1.5',
                  canProceedFromVenue ? 'bg-tg-accent text-tg-btn-text active:opacity-70' : 'bg-tg-card text-tg-muted cursor-not-allowed',
                )}
              >
                {tr('Далее')}
                <ArrowRight className="h-4 w-4" strokeWidth={2} />
              </button>
            </div>
          </>
        )}

        {/* ── Step 3: Confirm ── */}
        {step === 'confirm' && (
          <>
            <div className="flex flex-col gap-3">
              <p className="ui-label">{tr('Сводка турнира')}</p>
              <Row label={tr('Название')} value={title} />
              <Row label={tr('Формат')} value={tr(selectedFormatOption?.label ?? format)} />
              <Row label={tr('Уровни')} value={`${minLevel} - ${maxLevel}`} />
              <Row label={tr('Цена участия')} value={`${normalizedPriceAed} AED`} />
              {paymentLink && <Row label={tr('Ссылка на оплату')} value={paymentLink.replace('https://', '')} />}
              {ziinaAccounts.length > 1 && ziina && <Row label={tr('Оплата картой')} value={ziina.title} />}
              {isBloom && rounds != null && <Row label={tr('Раунды')} value={String(rounds)} />}
              {isBloom && <Row label={tr('Микс-пары')} value={mixedPairs ? tr('Да') : tr('Нет')} />}
              {isBloom && (
                <Row label={tr('Игроки вносят счёт')} value={scoreEntry === 'participants' ? tr('Да') : tr('Нет')} />
              )}
              {isBloom && <Row label={tr('Отказ с возвратом денег')} value={tr('за {n} ч', { n: refundHours ?? defaultRefundHours(startTime) })} />}
              <Row label={tr('Дата')} value={`${date ? formatDate(date) : ''} · ${startTime}`} />
              <Row label={tr('Место')} value={finalVenueName} />
              <Row label={tr('Кортов')} value={`${effectiveCourtsCount}`} />
              <div className="border-t border-tg-border pt-3 flex justify-between">
                <span className="text-tg-muted text-sm">{isEscalera ? tr('Участников') : tr('Участников макс.')}</span>
                <span className="text-tg-accent font-extrabold text-lg">{maxParticipants}</span>
              </div>
            </div>

            <div className="border-t border-tg-border pt-4">
              <div className="flex items-baseline justify-between gap-3 mb-1.5">
                <label htmlFor="announcement" className="ui-label">{tr('Анонс в группе')}</label>
                {customAnnouncement !== null && (
                  <button
                    type="button"
                    onClick={() => setCustomAnnouncement(null)}
                    className="text-tg-accent text-xs font-semibold active:opacity-70"
                  >
                    {tr('Вернуть стандартный')}
                  </button>
                )}
              </div>
              <textarea
                id="announcement"
                value={announcement}
                onChange={(e) => setCustomAnnouncement(e.target.value === standardAnnouncement ? null : e.target.value)}
                rows={10}
                maxLength={ANNOUNCEMENT_MAX_LENGTH}
                className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors resize-none"
              />
              <p className="text-tg-muted text-[11px] mt-1 leading-snug">
                {customAnnouncement !== null
                  ? `${tr('Свой текст не меняется сам: если поправите дату, место или цену, обновите и его.')} `
                  : ''}
                {tr('Список участников и кнопку «Записаться» бот добавит сам.')} {tr('Анонс уйдёт в группу, когда вы откроете запись.')}
              </p>
              <AnnouncementImageField
                token={announcementImage}
                onChange={setAnnouncementImage}
                onUploadingChange={setIsImageUploading}
              />
            </div>

            <div className="pt-2">
              <p className="ui-text-secondary text-center">
                {tr('После создания турнир будет в статусе')} <span className="text-tg-text font-bold">{tr('Черновик')}</span>.{' '}
                {tr('Открой регистрацию и поделись кодом с участниками.')}
              </p>
            </div>

            {errorMsg && (
              <p className="text-red-400 text-sm text-center">{errorMsg}</p>
            )}

            <div className="flex gap-3 mt-auto">
              <button
                onClick={() => setStep('venue')}
                className="flex-1 bg-transparent border border-tg-border text-tg-text/90 font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 inline-flex items-center justify-center gap-1.5"
              >
                <ArrowLeft className="h-4 w-4" strokeWidth={2} />
                {tr('Назад')}
              </button>
              <button
                onClick={() => {
                  if (isPastDate) return
                  saveTournament()
                }}
                disabled={isPending || isPastDate || !isPriceValid || isImageUploading}
                className="flex-1 bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-60 inline-flex items-center justify-center gap-1.5"
              >
                {isPending ? <Spinner className="w-4 h-4" /> : <Trophy className="h-4 w-4" strokeWidth={2} />}
                {isEditMode ? tr('Сохранить') : tr('Создать')}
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

