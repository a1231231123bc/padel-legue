import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Ban, CalendarClock, Clock, Copy, Crown, EllipsisVertical, Flag, LogOut, Medal, MessageCircle, Pencil, Play, Rocket, Share2, Trash2, Trophy, UserCheck, UserPlus, X } from 'lucide-react'
import { CreditCard } from 'lucide-react'
import { courtsApi, tournamentsApi, usersApi, paymentsApiClient, type TournamentMatch, type TournamentCheckoutResponse } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, formatDate, LEVEL_RANK } from '@/lib/utils'
import { haptic, shareTournamentInvite, tg } from '@/lib/telegram'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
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
const MATCH_STATUS: Record<string, string> = {
  scheduled: 'Запланирован',
  pending_confirmation: 'Ожидает подтверждения',
  completed: 'Завершён',
}

type Tab = 'info' | 'matches' | 'leaderboard'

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
  const date = new Date(`${dateStr}T00:00:00`)
  const weekdays = ['Вс', 'Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб']
  const months = ['янв', 'фев', 'мар', 'апр', 'май', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']
  return `${weekdays[date.getDay()]}, ${date.getDate()} ${months[date.getMonth()]}`
}

function formatParticipationPrice(settings: Record<string, number | string | boolean> | undefined): string {
  const value = settings?.participation_price_aed ?? settings?.participation_price ?? settings?.entry_fee ?? settings?.price_per_player ?? settings?.price
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return `${value} AED`
  }
  if (typeof value === 'string' && value.trim()) {
    return value.trim()
  }
  return 'Цена не указана'
}

function MatchCard(
  { match, tournamentId, canManageResults }:
  { match: TournamentMatch; tournamentId: number; canManageResults: boolean }
) {
  const navigate = useNavigate()
  const canSubmit = canManageResults && match.status !== 'completed'

  function teamName(p1: typeof match.team1_player1, p2: typeof match.team1_player2) {
    const n1 = p1 ? p1.first_name : '?'
    const n2 = p2 ? p2.first_name : '?'
    return `${n1} / ${n2}`
  }

  return (
    <div className="bg-tg-card rounded-tg-sm p-3">
      <div className="flex items-center justify-between mb-2">
        <span className="ui-text-secondary">Матч #{match.match_number} · Раунд {match.round}</span>
        <span className={cn('text-xs font-semibold',
          match.status === 'completed' ? 'text-tg-accent' :
          match.status === 'pending_confirmation' ? 'text-yellow-400' : 'text-tg-muted'
        )}>
          {MATCH_STATUS[match.status]}
        </span>
      </div>

      {match.scheduled_time && (
        <p className="ui-text-secondary mb-2 inline-flex items-center gap-1.5">
          <CalendarClock className="h-3.5 w-3.5" strokeWidth={2} />
          {match.scheduled_time.slice(0, 5)}
        </p>
      )}

      <div className="flex items-center gap-2">
        <div className={cn('flex-1 text-center py-2 px-1 rounded-tg-sm text-sm font-bold',
          match.winner_team === 1 ? 'bg-tg-accent/20 text-tg-accent' : 'bg-white/5 text-tg-text'
        )}>
          {teamName(match.team1_player1, match.team1_player2)}
          {match.score_team1 && (
            <p className="text-xs font-normal mt-0.5 text-tg-muted">{match.score_team1}</p>
          )}
        </div>
        <span className="text-tg-muted text-sm font-bold">vs</span>
        <div className={cn('flex-1 text-center py-2 px-1 rounded-tg-sm text-sm font-bold',
          match.winner_team === 2 ? 'bg-tg-accent/20 text-tg-accent' : 'bg-white/5 text-tg-text'
        )}>
          {teamName(match.team2_player1, match.team2_player2)}
          {match.score_team2 && (
            <p className="text-xs font-normal mt-0.5 text-tg-muted">{match.score_team2}</p>
          )}
        </div>
      </div>

      {canSubmit && (
        <button
          onClick={() => navigate(`/tournaments/${tournamentId}/matches/${match.id}/score`)}
          className="w-full mt-2 text-xs font-bold text-tg-accent border border-tg-accent/30 py-1.5 rounded-full active:opacity-70"
        >
          Внести результат
        </button>
      )}
    </div>
  )
}

export function TournamentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<Tab>('info')
  const [actionsOpen, setActionsOpen] = useState(false)
  const [isDescriptionExpanded, setIsDescriptionExpanded] = useState(false)
  const [showPaymentModal, setShowPaymentModal] = useState(false)
  const [isRedirectingToPayment, setIsRedirectingToPayment] = useState(false)
  const [infoCardBg, setInfoCardBg] = useState('rgba(26, 29, 36, 0.65)')
  const [watermarkBlendMode, setWatermarkBlendMode] = useState<'screen' | 'multiply'>('screen')

  const { data: tournament, isLoading } = useQuery({
    queryKey: ['tournament', id],
    queryFn: () => tournamentsApi.get(Number(id)),
    enabled: !!id,
    staleTime: 10_000,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return (status === 'registration' || status === 'active') ? 12_000 : false
    },
    refetchIntervalInBackground: false,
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

  const { mutate: openReg, isPending: isOpening } = useMutation({
    mutationFn: () => tournamentsApi.open(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  const { mutate: start, isPending: isStarting } = useMutation({
    mutationFn: () => tournamentsApi.start(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  const tournamentPrice = tournament?.format_settings?.participation_price_aed
    ?? tournament?.format_settings?.participation_price
    ?? tournament?.format_settings?.entry_fee
    ?? tournament?.format_settings?.price_per_player
    ?? tournament?.format_settings?.price
  const hasTournamentPrice = typeof tournamentPrice === 'number' && tournamentPrice > 0

  const { mutate: join, isPending: isJoining } = useMutation({
    mutationFn: () => tournamentsApi.join(tournament!.entry_code),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })

  const handlePayNow = async () => {
    if (!tournament) return
    setIsRedirectingToPayment(true)
    try {
      const amountFils = Number(tournamentPrice ?? 0) * 100

      let result: TournamentCheckoutResponse
      try {
        result = await paymentsApiClient.tournamentCheckout({
          tournament_id: tournament.id,
          amount: amountFils,
          currency: 'AED',
          tournament_code: tournament.entry_code,
        })
      } catch (payErr: unknown) {
        const axErr = payErr as { response?: { status?: number; data?: { detail?: string } }; message?: string }
        const code = axErr?.response?.status ?? '?'
        const detail = axErr?.response?.data?.detail ?? axErr?.message ?? 'Unknown'
        throw new Error(`Payments ${code}: ${detail}`)
      }

      try {
        await tournamentsApi.join(tournament.entry_code)
      } catch {
        // join may fail if already registered — not critical
      }
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })

      if (result.status === 'paid_from_wallet' || result.status === 'already_paid') {
        setShowPaymentModal(false)
        setIsRedirectingToPayment(false)
        return
      }

      if (result.redirect_url) {
        const webapp = tg()
        if (webapp?.openLink) {
          webapp.openLink(result.redirect_url)
          setShowPaymentModal(false)
          setIsRedirectingToPayment(false)
        } else {
          window.location.href = result.redirect_url
        }
      }
    } catch (err: unknown) {
      setIsRedirectingToPayment(false)
      alert(`Ошибка: ${err instanceof Error ? err.message : 'Попробуйте позже'}`)
    }
  }
  const { mutate: leave, isPending: isLeaving } = useMutation({
    mutationFn: async () => {
      if (hasTournamentPrice && tournament) {
        try {
          await paymentsApiClient.tournamentRefund(tournament.id)
        } catch {
          // refund is best-effort; don't block leave
        }
      }
      return tournamentsApi.leave(Number(id))
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })

  const { mutate: cancelTournament, isPending: isCancelling } = useMutation({
    mutationFn: () => tournamentsApi.cancel(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })
  const { mutate: completeTournament, isPending: isCompleting } = useMutation({
    mutationFn: () => tournamentsApi.complete(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })
  const { mutate: deleteTournament, isPending: isDeletingTournament } = useMutation({
    mutationFn: () => tournamentsApi.delete(Number(id)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      navigate('/tournaments', { replace: true })
    },
  })
  const { mutate: kickParticipant, isPending: isKickingParticipant } = useMutation({
    mutationFn: (userId: number) => tournamentsApi.kickParticipant(Number(id), userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })
  const { mutateAsync: addManualParticipant, isPending: isAddingManualParticipant } = useMutation({
    mutationFn: (payload: { username?: string; name?: string }) =>
      tournamentsApi.addManualParticipant(Number(id), payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })

  const currentTournament = tournament ?? null
  const isOrganizer = currentTournament ? me?.id === currentTournament.organizer.id : false
  const isAdmin = me?.role === 'admin' || me?.role === 'superadmin'
  const canModerateParticipants = !!currentTournament
    && (isOrganizer || isAdmin)
    && (currentTournament.status === 'draft' || currentTournament.status === 'registration')
  const canAddManualParticipant = canModerateParticipants
    && !!currentTournament
    && currentTournament.participant_count < currentTournament.max_participants
  const myParticipant = currentTournament?.participants?.find(p => p.user.id === me?.id) ?? null
  const isParticipant = !!myParticipant
  const isWaitlisted = myParticipant?.status === 'waitlisted'
  const isInvited = myParticipant?.status === 'invited'
  const isFull = currentTournament ? currentTournament.participant_count >= currentTournament.max_participants : false
  const hasStarted = !!currentTournament && (
    currentTournament.status === 'active'
    || currentTournament.status === 'completed'
    || (currentTournament.matches?.length ?? 0) > 0
  )
  const allMatchesCompleted = !!currentTournament
    && (currentTournament.matches?.length ?? 0) > 0
    && currentTournament.matches!.every((m) => m.status === 'completed')
  const statusLabel = STATUS_LABEL[currentTournament?.status ?? 'draft'] ?? STATUS_LABEL.draft
  const statusTextClass = STATUS_TEXT_CLASS[currentTournament?.status ?? 'draft'] ?? 'text-tg-muted'
  const canCancel = !!currentTournament && isOrganizer && ['draft', 'registration', 'active'].includes(currentTournament.status)
  const canDeleteTournament = !!currentTournament && isOrganizer && ['draft', 'cancelled'].includes(currentTournament.status)
  const canEditTournament = !!currentTournament && isOrganizer && ['draft', 'registration'].includes(currentTournament.status)
  const availableTabs: Tab[] = hasStarted ? ['info', 'matches', 'leaderboard'] : ['info']
  const venueMapsUrl = useMemo(() => {
    if (!currentTournament?.venue_name || !courts?.length) return null
    const venue = currentTournament.venue_name.trim().toLowerCase()
    const court = courts.find((item) => item.name.trim().toLowerCase() === venue)
    return court?.maps_url ?? null
  }, [currentTournament?.venue_name, courts])
  const hasLongDescription = (currentTournament?.description?.trim().length ?? 0) > 220

  const primaryAction = useMemo(() => {
    if (!currentTournament) return null

    if (isOrganizer && currentTournament.status === 'draft') {
      return {
        label: 'Открыть регистрацию',
        icon: Play,
        onClick: () => openReg(),
        disabled: isOpening,
        tone: 'accent' as const,
      }
    }

    if (isOrganizer && currentTournament.status === 'registration' && isFull) {
      return {
        label: 'Запустить турнир',
        icon: Rocket,
        onClick: () => start(),
        disabled: isStarting,
        tone: 'accent' as const,
      }
    }

    if (isInvited && currentTournament.status === 'registration') {
      return {
        label: 'Подтвердить участие',
        icon: UserCheck,
        onClick: () => navigate(`/tournaments/${id}/confirm-invite`),
        disabled: false,
        tone: 'accent' as const,
      }
    }

    if (isWaitlisted && currentTournament.status === 'registration') {
      return {
        label: 'Выйти из листа ожидания',
        icon: LogOut,
        onClick: () => {
          if (!window.confirm('Выйти из листа ожидания?')) return
          leave()
        },
        disabled: isLeaving,
        tone: 'secondary' as const,
      }
    }

    if (currentTournament.status === 'registration' && !isParticipant && !isFull) {
      return {
        label: 'Присоединиться',
        icon: UserPlus,
        onClick: () => {
          if (hasTournamentPrice) {
            setShowPaymentModal(true)
          } else {
            join()
          }
        },
        disabled: isJoining,
        tone: 'accent' as const,
      }
    }

    if (currentTournament.status === 'registration' && !isParticipant && isFull) {
      return {
        label: 'В лист ожидания',
        icon: Clock,
        onClick: () => join(),
        disabled: isJoining,
        tone: 'accent' as const,
      }
    }

    if (isParticipant && !isWaitlisted && !isInvited && currentTournament.status === 'registration') {
      const confirmMsg = hasTournamentPrice
        ? 'Выйти из турнира? Оплата будет зачислена на баланс приложения.'
        : 'Точно выйти из турнира?'
      return {
        label: 'Выйти из турнира',
        icon: LogOut,
        onClick: () => {
          if (!window.confirm(confirmMsg)) return
          leave()
        },
        disabled: isLeaving,
        tone: 'secondary' as const,
      }
    }

    if (isOrganizer && currentTournament.status === 'active' && allMatchesCompleted) {
      return {
        label: 'Завершить турнир',
        icon: Flag,
        onClick: () => completeTournament(),
        disabled: isCompleting,
        tone: 'accent' as const,
      }
    }

    return null
  }, [
    id,
    currentTournament,
    isOrganizer,
    isFull,
    isParticipant,
    isWaitlisted,
    isInvited,
    isOpening,
    isStarting,
    isJoining,
    isLeaving,
    isCompleting,
    allMatchesCompleted,
    navigate,
    openReg,
    start,
    join,
    leave,
    completeTournament,
  ])

  useEffect(() => {
    let mainButton: NonNullable<ReturnType<typeof tg>>['MainButton'] | undefined
    let webapp: ReturnType<typeof tg> | undefined
    let onMainAction: (() => void) | undefined

    try {
      webapp = tg()
      mainButton = webapp?.MainButton
      if (!webapp || !mainButton) return

      const canUseMainButton =
        typeof mainButton.setParams === 'function'
        && typeof mainButton.show === 'function'
        && typeof mainButton.hide === 'function'
        && typeof mainButton.onClick === 'function'
        && typeof mainButton.offClick === 'function'

      if (!canUseMainButton) {
        return
      }

      if (!currentTournament || !primaryAction) {
        mainButton.hide()
        return
      }

      const styles = getComputedStyle(document.documentElement)
      const accentLight = '#14B875'
      const accentDark = '#8EEFA4'
      const fallbackDark = '#121438'
      const colorScheme = webapp?.colorScheme ?? 'dark'
      const primaryColor = colorScheme === 'dark' ? accentDark : accentLight
      const secondaryColor = styles.getPropertyValue('--tg-secondary').trim() || '#1a1d24'
      const accentTextColor =
        styles.getPropertyValue('--brand-dark').trim()
        || styles.getPropertyValue('--tg-btn-text').trim()
        || fallbackDark
      const secondaryTextColor = styles.getPropertyValue('--tg-text').trim() || '#ffffff'
      const actionColor = primaryAction.tone === 'accent' ? primaryColor : secondaryColor
      const actionTextColor = primaryAction.tone === 'accent' ? accentTextColor : secondaryTextColor

      onMainAction = () => primaryAction.onClick()
      mainButton.setParams({
        text: primaryAction.disabled ? '...' : primaryAction.label,
        color: actionColor,
        text_color: actionTextColor,
        is_active: !primaryAction.disabled,
        is_visible: true,
      })
      mainButton.onClick(onMainAction)
      mainButton.show()
    } catch {
      try {
        mainButton?.hide()
      } catch {
        // ignore Telegram client-specific MainButton errors
      }
    }

    return () => {
      try {
        if (onMainAction && mainButton) {
          mainButton.offClick(onMainAction)
        }
        mainButton?.hide()
      } catch {
        // ignore Telegram client-specific MainButton errors
      }
    }
  }, [currentTournament, primaryAction])

  async function handleShareTournament() {
    if (!currentTournament) return
    const ok = await shareTournamentInvite({
      title: currentTournament.title,
      entryCode: currentTournament.entry_code,
      date: formatDate(currentTournament.date),
      startTime: currentTournament.start_time,
    })
    haptic(ok ? 'success' : 'error')
    if (!ok) {
      alert('Не удалось открыть шаринг. Скопируйте код турнира: ' + currentTournament.entry_code)
    }
  }

  function handleKickParticipant(userId: number, firstName: string) {
    const ok = window.confirm(`Удалить ${firstName} из турнира?`)
    if (!ok) return
    kickParticipant(userId)
  }

  async function handleAddManualParticipant() {
    if (!currentTournament || !canAddManualParticipant) return

    const raw = window.prompt('Введи @username (или username) либо имя участника')
    if (!raw) return

    const value = raw.trim()
    if (!value) return

    const normalized = value.replace(/^@/, '')
    const isUsername = /^[a-zA-Z0-9_]{5,32}$/.test(normalized)
    const payload = isUsername ? { username: normalized } : { name: value }

    try {
      await addManualParticipant(payload)
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      alert(detail || 'Не удалось добавить участника')
    }
  }

  async function handleCopyCode() {
    if (!currentTournament) return
    try {
      await navigator.clipboard.writeText(currentTournament.entry_code)
      haptic('success')
    } catch {
      haptic('error')
      alert(`Код турнира: ${currentTournament.entry_code}`)
    }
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

  function handleOpenParticipantChat(username: string | null | undefined) {
    const normalized = username?.replace(/^@/, '').trim()
    if (!normalized) return

    const url = `https://t.me/${normalized}`
    const webapp = tg()
    try {
      if (webapp?.openTelegramLink) {
        webapp.openTelegramLink(url)
      } else {
        window.open(url, '_blank', 'noopener,noreferrer')
      }
    } catch {
      window.open(url, '_blank', 'noopener,noreferrer')
    }
  }

  function handleDeleteTournament() {
    if (!currentTournament) return
    const ok = window.confirm('Удалить турнир навсегда? Это действие нельзя отменить.')
    if (!ok) return
    deleteTournament()
  }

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

    const tgBg = styles.getPropertyValue('--tg-theme-bg-color').trim()
      || styles.getPropertyValue('--tg-bg').trim()
      || '#000000'
    const webapp = tg()
    try {
      webapp?.setBottomBarColor?.(tgBg)
    } catch {
      // ignore client-specific Telegram API errors
    }

    return () => {
      try {
        webapp?.setBottomBarColor?.(tgSecondary)
      } catch {
        // ignore client-specific Telegram API errors
      }
    }
  }, [])

  useEffect(() => {
    if (!hasStarted && tab !== 'info') {
      setTab('info')
    }
  }, [hasStarted, tab])

  if (isLoading) return <PageSpinner />
  if (!currentTournament) return <div className="p-4 text-tg-muted text-sm">Турнир не найден</div>

  return (
    <div className="flex flex-col min-h-full relative">
      {actionsOpen && (
        <>
          <button
            aria-label="Закрыть меню действий"
            className="fixed inset-0 z-20"
            onClick={() => setActionsOpen(false)}
          />
          <div className="absolute right-4 top-12 z-30 w-56 bg-tg-card border border-tg-border rounded-tg-sm p-1.5">
            <button
              onClick={() => {
                setActionsOpen(false)
                void handleCopyCode()
              }}
              className="w-full rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70 inline-flex items-center justify-between"
            >
              <span>Код: {currentTournament.entry_code}</span>
              <Copy className="h-3.5 w-3.5 text-tg-muted" strokeWidth={2} />
            </button>
            {canEditTournament && (
              <button
                onClick={() => {
                  setActionsOpen(false)
                  navigate(`/tournaments/${currentTournament.id}/edit`)
                }}
                className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70 inline-flex items-center gap-2"
              >
                <Pencil className="h-3.5 w-3.5 text-tg-muted" strokeWidth={2} />
                Редактировать
              </button>
            )}
            {canCancel && (
              <button
                onClick={() => {
                  setActionsOpen(false)
                  cancelTournament()
                }}
                disabled={isCancelling}
                className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-red-400 hover:bg-red-500/10 active:opacity-70 inline-flex items-center gap-2 disabled:opacity-60"
              >
                <Ban className="h-3.5 w-3.5" strokeWidth={2} />
                {isCancelling ? 'Отмена...' : 'Отменить турнир'}
              </button>
            )}
            {canDeleteTournament && (
              <button
                onClick={() => {
                  setActionsOpen(false)
                  handleDeleteTournament()
                }}
                disabled={isDeletingTournament}
                className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-red-400 hover:bg-red-500/10 active:opacity-70 inline-flex items-center gap-2 disabled:opacity-60"
              >
                <Trash2 className="h-3.5 w-3.5" strokeWidth={2} />
                {isDeletingTournament ? 'Удаление...' : 'Удалить турнир'}
              </button>
            )}
          </div>
        </>
      )}

      <div className="bg-tg-bg">
        <PageHeader title="" backTo="/tournaments" className="pt-0 pb-0" />

        <div className="px-4 pb-2">
          <div>
            <div className="flex items-start gap-3">
              <div className="flex-1 min-w-0">
                <h1
                  className="text-tg-text font-semibold text-[35px] leading-[1.14] pb-1 overflow-hidden [display:-webkit-box] [-webkit-line-clamp:2] [-webkit-box-orient:vertical]"
                >
                  {currentTournament.title}
                </h1>
              </div>
              <div className="inline-flex items-center gap-2 flex-shrink-0">
                {currentTournament.status !== 'cancelled' && (
                  <button
                    onClick={handleShareTournament}
                    className="w-9 h-9 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70"
                    aria-label="Поделиться турниром"
                  >
                    <Share2 className="h-4 w-4" strokeWidth={2} />
                  </button>
                )}
                <button
                  onClick={() => setActionsOpen((prev) => !prev)}
                  className="w-9 h-9 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70"
                  aria-label="Действия турнира"
                >
                  <EllipsisVertical className="h-4 w-4" strokeWidth={2} />
                </button>
              </div>
            </div>

            <p className={cn('text-[16px] font-semibold leading-tight mt-2', statusTextClass)}>
              {statusLabel}
            </p>
            <p className="text-[16px] text-tg-muted leading-tight mt-1">
              {currentTournament.participant_count} / {currentTournament.max_participants} участников
              {currentTournament.waitlist_count > 0 && (
                <span className="ml-2 text-tg-accent font-semibold">+{currentTournament.waitlist_count} в ожидании</span>
              )}
            </p>
          </div>

          <div
            className="relative overflow-hidden rounded-[14px] p-4 mt-4"
            style={{
              backgroundColor: infoCardBg,
            }}
          >
            <Trophy
              className="absolute z-0 pointer-events-none right-[-24px] top-1/2 -translate-y-1/2 h-[120%] w-auto text-[var(--brand-accent-primary)]"
              style={{ opacity: 0.08, mixBlendMode: watermarkBlendMode }}
              strokeWidth={1.6}
              aria-hidden
            />

            <div className="relative z-10">
              <p className="text-[16px] text-tg-text leading-snug">
                {formatMetaDate(currentTournament.date)} <span className="text-[14px] leading-none opacity-80 mx-1">•</span> {currentTournament.start_time.slice(0, 5)}
              </p>
              <p className="text-[16px] text-tg-text leading-snug mt-2">
                {FORMAT_LABELS[currentTournament.format]} <span className="text-[14px] leading-none opacity-80 mx-1">•</span> {currentTournament.min_level} / {currentTournament.max_level}
              </p>
              <p className="text-[16px] text-tg-text font-semibold leading-snug mt-2">
                {formatParticipationPrice(currentTournament.format_settings)}
              </p>
              {venueMapsUrl ? (
                <button
                  type="button"
                  onClick={handleOpenVenueMap}
                  className="text-[16px] text-tg-muted leading-snug mt-2 text-left active:opacity-70 underline underline-offset-2 decoration-[color:var(--tg-theme-hint-color,rgba(255,255,255,0.6))]/40"
                >
                  {currentTournament.venue_name || 'Локация не указана'}
                </button>
              ) : (
                <p className="text-[16px] text-tg-muted leading-snug mt-2">
                  {currentTournament.venue_name || 'Локация не указана'}
                </p>
              )}
            </div>
          </div>

          {currentTournament.description && (
            <div className="mt-4">
              <p
                className={cn(
                  'text-tg-text text-sm leading-relaxed',
                  !isDescriptionExpanded && hasLongDescription && 'overflow-hidden [display:-webkit-box] [-webkit-line-clamp:4] [-webkit-box-orient:vertical]',
                )}
              >
                {currentTournament.description}
              </p>
              {hasLongDescription && (
                <button
                  type="button"
                  onClick={() => setIsDescriptionExpanded((prev) => !prev)}
                  className="mt-2 text-sm font-semibold text-tg-accent active:opacity-70"
                >
                  {isDescriptionExpanded ? 'Свернуть' : 'Читать далее...'}
                </button>
              )}
            </div>
          )}

        </div>

        {availableTabs.length > 1 ? (
          <div className="px-4 mt-4 mb-3 flex items-center justify-between gap-3">
            <div className="flex items-center gap-5 min-w-0">
              {availableTabs.map(t => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={cn(
                    'text-base font-semibold pb-1 border-b-2 transition-colors',
                    tab === t
                      ? 'text-tg-accent border-tg-accent'
                      : 'text-tg-text/75 border-transparent',
                  )}
                >
                  {t === 'info' ? 'Участники' : t === 'matches' ? 'Матчи' : 'Таблица'}
                </button>
              ))}
            </div>
            {canAddManualParticipant && tab === 'info' && (
              <button
                type="button"
                onClick={() => void handleAddManualParticipant()}
                disabled={isAddingManualParticipant}
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-tg-accent whitespace-nowrap active:opacity-70 disabled:opacity-50"
              >
                <UserPlus className="h-4 w-4" strokeWidth={2} />
                {isAddingManualParticipant ? 'Добавление...' : 'Добавить'}
              </button>
            )}
          </div>
        ) : (
          <div className="px-4 mt-4 mb-3 flex items-center justify-between gap-3">
            <h2 className="text-[18px] font-semibold text-tg-text">Участники</h2>
            {canAddManualParticipant && (
              <button
                type="button"
                onClick={() => void handleAddManualParticipant()}
                disabled={isAddingManualParticipant}
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-tg-accent whitespace-nowrap active:opacity-70 disabled:opacity-50"
              >
                <UserPlus className="h-4 w-4" strokeWidth={2} />
                {isAddingManualParticipant ? 'Добавление...' : 'Добавить'}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Tab content */}
      <div className="px-4 pb-6">
        {tab === 'info' && (() => {
          const allParticipants = currentTournament.participants ?? []
          const confirmed = allParticipants.filter(p => p.status !== 'waitlisted')
          const waitlisted = allParticipants.filter(p => p.status === 'waitlisted')

          return (
            <div className="flex flex-col">
              {isInvited && (
                <div className="mb-3 p-3 rounded-tg bg-tg-accent/10 border border-tg-accent/30">
                  <p className="text-tg-text text-sm font-semibold">Место освободилось! Вы приглашены.</p>
                  <p className="text-tg-muted text-xs mt-1">Нажмите кнопку внизу экрана, чтобы подтвердить участие.</p>
                </div>
              )}

              {confirmed.length > 0 ? (
                [...confirmed]
                  .sort((a, b) => (LEVEL_RANK[b.user.level] ?? 0) - (LEVEL_RANK[a.user.level] ?? 0))
                  .map((p, idx) => ({ p, regNum: idx + 1 }))
                  .map(({ p, regNum }, idx, arr) => (
                  <div key={p.id}>
                    <div className="flex items-center gap-4 py-2.5 min-h-[44px]">
                      <Avatar
                        firstName={p.user.first_name}
                        lastName={p.user.last_name}
                        textOnly
                        registrationNumber={regNum}
                        size="md"
                      />
                      <div className="flex-1 min-w-0">
                        <p className="text-tg-text text-[15px] font-medium truncate whitespace-nowrap">
                          {p.user.first_name} {p.user.last_name ?? ''}<span className="text-tg-muted font-extrabold opacity-90"> · {p.user.level}</span>
                          {p.status === 'invited' && <span className="text-tg-accent text-xs ml-1.5">приглашён</span>}
                        </p>
                        {p.user.id === currentTournament.organizer.id && (
                          <p className="text-tg-muted text-[11px] mt-px inline-flex items-center gap-0.5" title="Организатор">
                            <Crown className="h-3 w-3" strokeWidth={2} />
                            организатор
                          </p>
                        )}
                      </div>
                      {(isOrganizer || (canModerateParticipants && p.user.id !== currentTournament.organizer.id)) && (
                        <div className="inline-flex items-center gap-4">
                          {isOrganizer && (
                            <button
                              type="button"
                              onClick={() => handleOpenParticipantChat(p.user.username)}
                              disabled={!p.user.username}
                              className="text-tg-muted active:opacity-70 disabled:opacity-30 disabled:cursor-not-allowed"
                              aria-label="Открыть чат в Telegram"
                            >
                              <MessageCircle className="h-6 w-6" strokeWidth={2} />
                            </button>
                          )}
                          {canModerateParticipants && p.user.id !== currentTournament.organizer.id && (
                            <button
                              onClick={() => handleKickParticipant(p.user.id, p.user.first_name)}
                              disabled={isKickingParticipant}
                              className="text-red-500 active:opacity-80 disabled:opacity-40 disabled:cursor-not-allowed"
                              aria-label="Удалить участника из турнира"
                              title="Удалить участника"
                            >
                              <X className="h-6 w-6" strokeWidth={2.5} />
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                    {idx < arr.length - 1 && (
                      <div className="ml-[56px] border-t border-[rgba(142,142,147,0.25)]" />
                    )}
                  </div>
                ))
              ) : (
                <p className="text-tg-muted text-sm text-center py-4">Нет участников</p>
              )}

              {waitlisted.length > 0 && (
                <>
                  <div className="mt-4 mb-2 flex items-center gap-2">
                    <Clock className="h-4 w-4 text-tg-muted" strokeWidth={2} />
                    <h3 className="text-tg-muted text-sm font-semibold">Лист ожидания</h3>
                  </div>
                  {waitlisted.map((p, idx) => (
                    <div key={p.id}>
                      <div className="flex items-center gap-4 py-2 min-h-[40px] opacity-60">
                        <span className="w-[40px] text-center text-tg-muted text-sm font-mono">{idx + 1}</span>
                        <div className="flex-1 min-w-0">
                          <p className="text-tg-text text-[14px] font-medium truncate whitespace-nowrap">
                            {p.user.first_name} {p.user.last_name ?? ''}<span className="text-tg-muted font-extrabold opacity-90"> · {p.user.level}</span>
                          </p>
                          {p.user.id === currentTournament.organizer.id && (
                            <p className="text-tg-muted text-[10px] mt-px inline-flex items-center gap-0.5 opacity-80" title="Организатор">
                              <Crown className="h-2.5 w-2.5" strokeWidth={2} />
                              организатор
                            </p>
                          )}
                        </div>
                        {canModerateParticipants && p.user.id !== currentTournament.organizer.id && (
                          <button
                            onClick={() => handleKickParticipant(p.user.id, p.user.first_name)}
                            disabled={isKickingParticipant}
                            className="text-red-500 active:opacity-80 disabled:opacity-40 disabled:cursor-not-allowed"
                            aria-label="Удалить из ожидания"
                          >
                            <X className="h-5 w-5" strokeWidth={2.5} />
                          </button>
                        )}
                      </div>
                      {idx < waitlisted.length - 1 && (
                        <div className="ml-[56px] border-t border-[rgba(142,142,147,0.15)]" />
                      )}
                    </div>
                  ))}
                </>
              )}
            </div>
          )
        })()}

        {tab === 'matches' && (
          <div className="flex flex-col gap-2">
            {currentTournament.matches && currentTournament.matches.length > 0 ? (
              currentTournament.matches.map(m => (
                <MatchCard
                  key={m.id}
                  match={m}
                  tournamentId={currentTournament.id}
                  canManageResults={isOrganizer || isAdmin}
                />
              ))
            ) : (
              <p className="text-tg-muted text-sm text-center py-4">
                {currentTournament.status === 'active' ? 'Загрузка матчей...' : 'Матчи появятся после старта'}
              </p>
            )}
          </div>
        )}

        {tab === 'leaderboard' && (
          <div>
            {currentTournament.leaderboard && currentTournament.leaderboard.length > 0 ? (
              <div className="flex flex-col gap-0 rounded-tg overflow-hidden">
                {/* Header */}
                <div className="bg-tg-card/50 flex px-3 py-2 text-tg-muted text-[10px] font-semibold uppercase tracking-wide">
                  <span className="w-6">#</span>
                  <span className="flex-1">Пара</span>
                  <span className="w-8 text-center">В</span>
                  <span className="w-8 text-center">П</span>
                  <span className="w-10 text-center">Очки</span>
                </div>
                {currentTournament.leaderboard.map(entry => (
                  <div
                    key={entry.user.id}
                    className={cn(
                      'flex items-center px-3 py-3 border-b border-tg-border last:border-0',
                      entry.rank === 1 ? 'bg-tg-accent/10' : 'bg-tg-card',
                    )}
                  >
                    <span className={cn('w-6 font-extrabold text-sm inline-flex items-center justify-center', entry.rank <= 3 ? 'text-tg-accent' : 'text-tg-muted')}>
                      {entry.rank <= 3 ? <Medal className="h-4 w-4" strokeWidth={2} /> : entry.rank}
                    </span>
                    <div className="flex-1 min-w-0">
                      <p className="ui-body-strong truncate">
                        {entry.user.first_name}
                        {entry.partner && ` / ${entry.partner.first_name}`}
                      </p>
                      <p className="text-tg-muted text-[10px]">Сеты: +{entry.sets_won}/-{entry.sets_lost}</p>
                    </div>
                    <span className="w-8 text-center text-tg-accent text-sm font-bold">{entry.wins}</span>
                    <span className="w-8 text-center text-red-400 text-sm">{entry.losses}</span>
                    <span className="w-10 text-center text-tg-text font-extrabold text-sm">{entry.points}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-tg-muted text-sm text-center py-4">
                Таблица обновится после первых результатов
              </p>
            )}
          </div>
        )}
      </div>

      {/* Payment Modal */}
      {showPaymentModal && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50" onClick={() => setShowPaymentModal(false)}>
          <div
            className="w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
            onClick={e => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />

            <div className="flex items-center gap-3 mb-4">
              <div className="w-12 h-12 rounded-full bg-tg-accent/20 flex items-center justify-center">
                <CreditCard className="h-6 w-6 text-tg-accent" />
              </div>
              <div>
                <h3 className="text-tg-text font-extrabold text-lg">Оплата участия</h3>
                <p className="text-tg-muted text-sm">Турнир: {tournament?.title}</p>
              </div>
            </div>

            <div className="bg-tg-card rounded-tg p-4 mb-5">
              <div className="flex justify-between items-center">
                <span className="text-tg-muted text-sm">Стоимость участия</span>
                <span className="text-tg-text font-extrabold text-xl">{tournamentPrice} AED</span>
              </div>
            </div>

            <p className="text-tg-muted text-xs text-center mb-5">
              Оплатите участие, после чего вы будете записаны в турнир
            </p>

            <button
              onClick={handlePayNow}
              disabled={isRedirectingToPayment}
              className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mb-3 flex items-center justify-center gap-2"
            >
              {isRedirectingToPayment ? (
                <>
                  <div className="w-5 h-5 border-2 border-tg-btn-text/30 border-t-tg-btn-text rounded-full animate-spin" />
                  Оплата и запись...
                </>
              ) : (
                <>
                  <CreditCard className="h-5 w-5" />
                  Оплатить {tournamentPrice} AED
                </>
              )}
            </button>

            <button
              onClick={() => setShowPaymentModal(false)}
              className="w-full bg-tg-card text-tg-text font-bold text-sm py-3 rounded-3xl active:opacity-70"
            >
              Отмена
            </button>
          </div>
        </div>
      )}

    </div>
  )
}
