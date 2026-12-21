import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Trophy } from 'lucide-react'
import { courtsApi, tournamentsApi, usersApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'
import { tg } from '@/lib/telegram'
import { tr } from '@/i18n'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
  social_games: 'Social Games',
  escalera: 'Escalera',
}
const STATUS_LABEL: Record<string, string> = {
  draft: 'Черновик',
  registration: 'Регистрация',
  active: 'Активен',
  completed: 'Завершён',
  cancelled: 'Отменён',
}
const STATUS_TEXT_CLASS: Record<string, string> = {
  draft: 'text-tg-muted',
  registration: 'text-tg-accent',
  active: 'text-[var(--status-active-fg)]',
  completed: 'text-[var(--status-completed-fg)]',
  cancelled: 'text-[var(--status-cancelled-fg)]',
}

function withAlpha(color: string, alpha: number): string {
  const value = color.trim()
  if (value.startsWith('#')) {
    const hex = value.slice(1)
    const normalized = hex.length === 3
      ? hex.split('').map((ch) => ch + ch).join('')
      : hex
    if (normalized.length === 6) {
      const r = parseInt(normalized.slice(0, 2), 16)
      const g = parseInt(normalized.slice(2, 4), 16)
      const b = parseInt(normalized.slice(4, 6), 16)
      return `rgba(${r}, ${g}, ${b}, ${alpha})`
    }
  }
  if (value.startsWith('rgb(')) {
    const inner = value.slice(4, -1)
    return `rgba(${inner}, ${alpha})`
  }
  if (value.startsWith('rgba(')) {
    const inner = value.slice(5, -1).split(',').slice(0, 3).join(',')
    return `rgba(${inner}, ${alpha})`
  }
  return `rgba(26, 29, 36, ${alpha})`
}

function formatMetaDate(dateStr: string): string {
  const d = new Date(`${dateStr}T00:00:00`)
  const day = String(d.getDate()).padStart(2, '0')
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const year = d.getFullYear()
  return `${day}/${month}/${year}`
}

function formatParticipationPrice(settings: Record<string, number | string | boolean> | undefined): string {
  const value = settings?.participation_price_aed ?? settings?.participation_price ?? settings?.entry_fee ?? settings?.price_per_player ?? settings?.price
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return `${value} AED`
  }
  if (typeof value === 'string' && value.trim()) {
    return value.trim()
  }
  return tr('Цена не указана')
}

export function TournamentConfirmInvitePage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [infoCardBg, setInfoCardBg] = useState('rgba(26, 29, 36, 0.65)')
  const [watermarkBlendMode, setWatermarkBlendMode] = useState<'screen' | 'multiply'>('screen')

  const { data: tournament, isLoading } = useQuery({
    queryKey: ['tournament', id],
    queryFn: () => tournamentsApi.get(Number(id)),
    enabled: !!id,
  })
  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
  })
  const { data: courts } = useQuery({
    queryKey: ['courts', 'all-for-tournament-detail'],
    queryFn: () => courtsApi.list(),
    staleTime: 5 * 60_000,
  })

  const { mutate: confirmWaitlist, isPending: isConfirming } = useMutation({
    mutationFn: () => tournamentsApi.confirmWaitlist(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      navigate(`/tournaments/${id}`, { replace: true })
    },
  })
  const { mutate: declineWaitlist, isPending: isDeclining } = useMutation({
    mutationFn: () => tournamentsApi.declineWaitlist(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      navigate(`/tournaments/${id}`, { replace: true })
    },
  })

  const myParticipant = tournament?.participants?.find(p => p.user.id === me?.id) ?? null
  const isInvited = myParticipant?.status === 'invited'

  const venueMapsUrl = tournament?.venue_name && courts?.length
    ? courts.find((c) => c.name.trim().toLowerCase() === tournament.venue_name.trim().toLowerCase())?.maps_url ?? null
    : null

  const statusLabel = STATUS_LABEL[tournament?.status ?? 'draft'] ?? STATUS_LABEL.draft
  const statusTextClass = STATUS_TEXT_CLASS[tournament?.status ?? 'draft'] ?? 'text-tg-muted'

  useEffect(() => {
    const styles = getComputedStyle(document.documentElement)
    const tgSecondary = styles.getPropertyValue('--tg-theme-secondary-bg-color').trim()
      || styles.getPropertyValue('--tg-secondary').trim()
      || '#1A1D24'
    setInfoCardBg(withAlpha(tgSecondary, 0.65))
    const tgScheme = tg()?.colorScheme
    const prefersDark = typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches
    const isDark = tgScheme ? tgScheme === 'dark' : prefersDark
    setWatermarkBlendMode(isDark ? 'screen' : 'multiply')
  }, [])

  useEffect(() => {
    let mainButton: NonNullable<ReturnType<typeof tg>>['MainButton'] | undefined
    try {
      const webapp = tg()
      mainButton = webapp?.MainButton
      if (mainButton?.hide) mainButton.hide()
    } catch {
      mainButton?.hide?.()
    }
    return () => {
      try { mainButton?.hide?.() } catch { /* ignore */ }
    }
  }, [])

  if (isLoading || !tournament) return <PageSpinner />
  if (!isInvited) {
    navigate(`/tournaments/${id}`, { replace: true })
    return null
  }

  function handleConfirm() {
    confirmWaitlist()
  }

  function handleDecline() {
    if (!window.confirm(tr('Отказаться от места в турнире?'))) return
    declineWaitlist()
  }

  function handleOpenVenueMap() {
    if (!venueMapsUrl) return
    const webapp = tg()
    try {
      if (webapp?.openLink) {
        webapp.openLink(venueMapsUrl)
      } else {
        window.open(venueMapsUrl, '_blank', 'noopener,noreferrer')
      }
    } catch {
      window.open(venueMapsUrl, '_blank', 'noopener,noreferrer')
    }
  }

  return (
    <div className="flex flex-col min-h-full">
      <div className="bg-tg-bg">
        <PageHeader title="" backTo={`/tournaments/${id}`} className="pt-0 pb-0" />

        <div className="px-4 pb-2">
          <h1 className="text-tg-text font-semibold text-[35px] leading-[1.14] pb-1 overflow-hidden [display:-webkit-box] [-webkit-line-clamp:2] [-webkit-box-orient:vertical]">
            {tournament.title}
          </h1>
          <p className={cn('text-[16px] font-semibold leading-tight mt-2', statusTextClass)}>
            {tr(statusLabel)}
          </p>
          <p className="text-[16px] text-tg-muted leading-tight mt-1">
            {tournament.participant_count} / {tournament.max_participants} {tr('участников')}
            {tournament.waitlist_count > 0 && (
              <span className="ml-2 text-tg-accent font-semibold">+{tournament.waitlist_count} {tr('в ожидании')}</span>
            )}
          </p>

          <div
            className="relative overflow-hidden rounded-[14px] p-4 mt-4"
            style={{ backgroundColor: infoCardBg }}
          >
            <Trophy
              className="absolute z-0 pointer-events-none right-[-24px] top-1/2 -translate-y-1/2 h-[120%] w-auto text-[var(--brand-accent-primary)]"
              style={{ opacity: 0.08, mixBlendMode: watermarkBlendMode }}
              strokeWidth={1.6}
              aria-hidden
            />
            <div className="relative z-10">
              <p className="text-[16px] text-tg-text leading-snug">
                {formatMetaDate(tournament.date)} <span className="text-[14px] leading-none opacity-80 mx-1">•</span> {tournament.start_time.slice(0, 5)}
              </p>
              <p className="text-[16px] text-tg-text leading-snug mt-2">
                {tr(FORMAT_LABELS[tournament.format] ?? '')} <span className="text-[14px] leading-none opacity-80 mx-1">•</span> {tournament.min_level} / {tournament.max_level}
              </p>
              <p className="text-[16px] text-tg-text font-semibold leading-snug mt-2">
                {formatParticipationPrice(tournament.format_settings)}
              </p>
              {venueMapsUrl ? (
                <button
                  type="button"
                  onClick={handleOpenVenueMap}
                  className="text-[16px] text-tg-muted leading-snug mt-2 text-left active:opacity-70 underline underline-offset-2 decoration-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))]/40"
                >
                  {tournament.venue_name || tr('Локация не указана')}
                </button>
              ) : (
                <p className="text-[16px] text-tg-muted leading-snug mt-2">
                  {tournament.venue_name || tr('Локация не указана')}
                </p>
              )}
            </div>
          </div>

          {tournament.description && (
            <div className="mt-4">
              <p className="text-tg-text text-sm leading-relaxed whitespace-pre-line overflow-hidden [display:-webkit-box] [-webkit-line-clamp:4] [-webkit-box-orient:vertical]">
                {tournament.description}
              </p>
            </div>
          )}
        </div>

        <div className="px-4 mt-4 mb-3">
          <h2 className="text-[18px] font-semibold text-tg-text">{tr('Подтверждение участия')}</h2>
        </div>
      </div>

      <div className="px-4 pb-6 flex-1">
        <div className="bg-tg-accent/10 border border-tg-accent/30 rounded-tg-sm p-4 mb-4">
          <p className="text-tg-text text-base font-semibold leading-snug">
            {tr('Место освободилось! Вы приглашены в турнир.')}
          </p>
          <p className="text-tg-muted text-sm mt-2 leading-relaxed">
            {tr('Подтвердите участие, чтобы занять место.')}
          </p>
        </div>

        <div className="flex flex-col gap-3">
          <button
            onClick={handleConfirm}
            disabled={isConfirming || isDeclining}
            className="w-full py-4 rounded-tg-sm font-bold text-base bg-tg-accent text-[var(--brand-dark,#121438)] active:opacity-80 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isConfirming ? tr('Подтверждение...') : tr('Да, участвую')}
          </button>
          <button
            onClick={handleDecline}
            disabled={isConfirming || isDeclining}
            className="w-full py-4 rounded-tg-sm font-bold text-base border border-red-500/50 text-red-500 bg-red-500/5 active:opacity-80 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isDeclining ? tr('Отказ...') : tr('Нет, отказываюсь')}
          </button>
        </div>
      </div>
    </div>
  )
}
