import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Ban, Clock, Copy, Crown, EllipsisVertical, Flag, LogOut, MessageCircle, Pencil, Play, Share2, Trash2, Trophy, UserCheck, UserPlus, X } from 'lucide-react'
import { CreditCard, Wallet } from 'lucide-react'
import { courtsApi, tournamentsApi, usersApi, paymentsApiClient, type TournamentCheckoutResponse } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Avatar } from '@/components/ui/Avatar'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, formatDate, formatTime, LEVEL_RANK } from '@/lib/utils'
import { haptic, shareTournamentInvite, tg } from '@/lib/telegram'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
  social_games: 'Social Games',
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
const PLAYER_LEVELS: Array<'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'> = ['D-', 'D', 'D+', 'C-', 'C', 'C+']
type Tab = 'info' | 'matches'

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
  return 'Цена не указана'
}

export function TournamentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<Tab>('info')
  const [actionsOpen, setActionsOpen] = useState(false)
  const [isDescriptionExpanded, setIsDescriptionExpanded] = useState(false)
  const [showPaymentModal, setShowPaymentModal] = useState(false)
  const [isRedirectingToPayment, setIsRedirectingToPayment] = useState(false)
  const [showAddParticipantModal, setShowAddParticipantModal] = useState(false)
  const [addParticipantInput, setAddParticipantInput] = useState('')
  const [addParticipantLevel, setAddParticipantLevel] = useState<'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'>('C')
  const [showStartModal, setShowStartModal] = useState(false)
  const [startCourtNumbers, setStartCourtNumbers] = useState<number[]>([])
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

  const { mutate: closeRegistration, isPending: isClosingRegistration } = useMutation({
    mutationFn: () => tournamentsApi.closeRegistration(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })

  const { mutate: startTournament, isPending: isStarting } = useMutation({
    mutationFn: (courtNumbers?: number[]) => tournamentsApi.start(Number(id), courtNumbers ? { court_numbers: courtNumbers } : undefined),
    onSuccess: () => {
      setShowStartModal(false)
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
    },
  })

  const tournamentPrice = tournament?.format_settings?.participation_price_aed
    ?? tournament?.format_settings?.participation_price
    ?? tournament?.format_settings?.entry_fee
    ?? tournament?.format_settings?.price_per_player
    ?? tournament?.format_settings?.price
  const hasTournamentPrice = typeof tournamentPrice === 'number' && tournamentPrice > 0

  useEffect(() => {
    if ((location.state as { openPayment?: boolean })?.openPayment && tournament && hasTournamentPrice) {
      setShowPaymentModal(true)
      navigate(location.pathname, { replace: true, state: {} })
    }
  }, [location.state, location.pathname, tournament, hasTournamentPrice, navigate])

  const { data: wallet } = useQuery({
    queryKey: ['wallet'],
    queryFn: () => paymentsApiClient.getWallet(),
    enabled: hasTournamentPrice && showPaymentModal,
    staleTime: 30_000,
  })

  const amountFils = Number(tournamentPrice ?? 0) * 100
  const canPayFromWallet = !!(wallet && wallet.balance >= amountFils)
  const walletApplyFils = wallet && wallet.balance > 0 ? Math.min(wallet.balance, amountFils) : 0
  const cardAmountFils = amountFils - walletApplyFils
  const payButtonAmount = canPayFromWallet
    ? tournamentPrice
    : walletApplyFils > 0
      ? (cardAmountFils / 100).toFixed(cardAmountFils % 100 === 0 ? 0 : 2)
      : tournamentPrice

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

      if (result.status === 'paid_from_wallet' || result.status === 'already_paid') {
        try {
          await tournamentsApi.join(tournament.entry_code)
        } catch {
          // join may fail if already registered — not critical
        }
        queryClient.invalidateQueries({ queryKey: ['tournament', id] })
        queryClient.invalidateQueries({ queryKey: ['tournaments'] })
        queryClient.invalidateQueries({ queryKey: ['wallet'] })
        setShowPaymentModal(false)
        setIsRedirectingToPayment(false)
        return
      }

      if (result.redirect_url) {
        try { tg()?.MainButton?.hide?.() } catch { /* avoid showing on Ziina page */ }
        const returnTo = `${window.location.origin}/payments/${result.payment_id}/cancel?tournament_id=${tournament.id}${tournament.entry_code ? `&tournament=${tournament.entry_code}` : ''}`
        const ziinaRedirectUrl = `${window.location.origin}/payments/ziina-redirect?url=${encodeURIComponent(result.redirect_url)}&return_to=${encodeURIComponent(returnTo)}`
        // Use replace + microtask so navigation happens after React finishes;
        // when opened from bot's "Записаться" button, href can fail without explicit tick
        queueMicrotask(() => {
          window.location.replace(ziinaRedirectUrl)
        })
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
  const statusLabel = STATUS_LABEL[currentTournament?.status ?? 'draft'] ?? STATUS_LABEL.draft
  const statusTextClass = STATUS_TEXT_CLASS[currentTournament?.status ?? 'draft'] ?? 'text-tg-muted'
  const canCancel = !!currentTournament && isOrganizer && ['draft', 'registration', 'active'].includes(currentTournament.status)
  const canDeleteTournament = !!currentTournament && isOrganizer && ['draft', 'cancelled'].includes(currentTournament.status)
  const canEditTournament = !!currentTournament && isOrganizer && ['draft', 'registration'].includes(currentTournament.status)
  const availableTabs: Tab[] = useMemo(() => {
    const base: Tab[] = ['info']
    const isSocialGames = currentTournament?.format === 'social_games'
    const hasFirstRound = (currentTournament?.matches?.length ?? 0) > 0
    if (currentTournament?.status === 'active' && isSocialGames && hasFirstRound) {
      base.push('matches')
    }
    return base
  }, [currentTournament?.status, currentTournament?.format, currentTournament?.matches?.length])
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
      const isSocialGames = currentTournament.format === 'social_games'
      const startAction = {
        label: 'Запустить турнир',
        icon: Play,
        onClick: () => {
          setStartCourtNumbers(Array.from({ length: currentTournament.courts_count }, (_, i) => i + 1))
          setShowStartModal(true)
        },
        disabled: isStarting,
        tone: 'accent' as const,
      }
      const closeAction = {
        label: 'Закрыть регистрацию',
        icon: Flag,
        onClick: () => {
          if (!window.confirm('Закрыть регистрацию? Турнир будет отмечен как завершённый.')) return
          closeRegistration()
        },
        disabled: isClosingRegistration,
        tone: 'accent' as const,
      }
      return isSocialGames ? startAction : closeAction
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
            try { tg()?.MainButton?.hide?.() } catch { /* ignore */ }
            requestAnimationFrame(() => setShowPaymentModal(true))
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
      // If paid status is known and false, show Pay (user joined via callback, needs to pay in app)
      if (hasTournamentPrice && myParticipant?.paid === false) {
        return {
          label: 'Оплатить',
          icon: CreditCard,
          onClick: () => {
            try { tg()?.MainButton?.hide?.() } catch { /* ignore */ }
            requestAnimationFrame(() => setShowPaymentModal(true))
          },
          disabled: false,
          tone: 'accent' as const,
        }
      }
      const confirmMsg = hasTournamentPrice
        ? 'Выйти из турнира?\nОплата будет зачислена на ваш баланс в приложении.'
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

    return null
  }, [
    id,
    currentTournament,
    isOrganizer,
    isFull,
    hasTournamentPrice,
    myParticipant,
    isParticipant,
    isWaitlisted,
    isInvited,
    isOpening,
    isClosingRegistration,
    isStarting,
    startTournament,
    closeRegistration,
    isJoining,
    isLeaving,
    navigate,
    openReg,
    closeRegistration,
    join,
    leave,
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

      if (!currentTournament || !primaryAction || showPaymentModal || showAddParticipantModal) {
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
  }, [currentTournament, primaryAction, showPaymentModal, showAddParticipantModal])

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

  function handleRemoveParticipant(p: { user: { id: number; first_name: string } }) {
    const isSelfOrganizer = p.user.id === currentTournament?.organizer.id && me?.id === p.user.id
    if (isSelfOrganizer) {
      const ok = window.confirm('Выйти из турнира?')
      if (!ok) return
      leave()
    } else {
      handleKickParticipant(p.user.id, p.user.first_name)
    }
  }

  function handleOpenAddParticipantModal() {
    setAddParticipantInput('')
    setAddParticipantLevel(currentTournament?.min_level ?? 'C')
    setShowAddParticipantModal(true)
  }

  async function handleSubmitAddParticipant() {
    if (!currentTournament || !canAddManualParticipant) return
    const value = addParticipantInput.trim()
    if (!value) return

    const normalized = value.replace(/^@/, '')
    const isUsername = /^[a-zA-Z0-9_]{5,32}$/.test(normalized)
    const payload = isUsername
      ? { username: normalized, level: addParticipantLevel }
      : { name: value, level: addParticipantLevel }

    try {
      await addManualParticipant(payload)
      setShowAddParticipantModal(false)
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
            {isParticipant && !isWaitlisted && !isInvited && currentTournament.status === 'registration' && (
              <button
                onClick={() => {
                  setActionsOpen(false)
                  const confirmMsg = hasTournamentPrice
                    ? 'Выйти из турнира?\nОплата будет зачислена на ваш баланс в приложении.'
                    : 'Точно выйти из турнира?'
                  if (window.confirm(confirmMsg)) leave()
                }}
                disabled={isLeaving}
                className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-red-400 hover:bg-red-500/10 active:opacity-70 inline-flex items-center gap-2 disabled:opacity-60"
              >
                <LogOut className="h-3.5 w-3.5" strokeWidth={2} />
                {isLeaving ? 'Выход...' : 'Выйти из турнира'}
              </button>
            )}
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
                  'text-tg-text text-sm leading-relaxed whitespace-pre-line',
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
                onClick={() => void handleOpenAddParticipantModal()}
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
                onClick={() => void handleOpenAddParticipantModal()}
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
                          {isOrganizer && hasTournamentPrice && p.paid === false && (
                            <span className="text-amber-500 ml-1.5" title="Ожидает оплаты">
                              <Clock className="h-3.5 w-3.5 inline" strokeWidth={2.5} />
                            </span>
                          )}
                        </p>
                        {p.user.id === currentTournament.organizer.id && (
                          <p className="text-tg-muted text-[11px] mt-px inline-flex items-center gap-0.5" title="Организатор">
                            <Crown className="h-3 w-3" strokeWidth={2} />
                            организатор
                          </p>
                        )}
                      </div>
                      {(isOrganizer || canModerateParticipants) && (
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
                          {canModerateParticipants && (
                            <button
                              onClick={() => handleRemoveParticipant(p)}
                              disabled={isKickingParticipant || (p.user.id === currentTournament.organizer.id && isLeaving)}
                              className="text-red-500 active:opacity-80 disabled:opacity-40 disabled:cursor-not-allowed"
                              aria-label={p.user.id === currentTournament.organizer.id ? 'Выйти из турнира' : 'Удалить участника'}
                              title={p.user.id === currentTournament.organizer.id ? 'Выйти из турнира' : 'Удалить участника'}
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

        {tab === 'matches' && currentTournament && (() => {
          const matches = (currentTournament.matches ?? []).filter(m => m.round === 1)
          const myId = me?.id
          const playerLabel = (u: { first_name: string; last_name?: string | null } | null) =>
            u ? `${u.first_name} ${u.last_name ?? ''}`.trim() || '—' : '—'
          const isMyMatch = (m: typeof matches[0]) => myId != null && [
            m.team1_player1?.id,
            m.team1_player2?.id,
            m.team2_player1?.id,
            m.team2_player2?.id,
          ].includes(myId)
          return (
            <div className="flex flex-col gap-4">
              <p className="text-tg-muted text-sm">
                Распределение на первую игру. Дальше пары формируются самостоятельно.
              </p>
              {matches.length === 0 ? (
                <p className="text-tg-muted text-sm text-center py-4">Нет матчей</p>
              ) : (
                matches
                  .sort((a, b) => a.match_number - b.match_number)
                  .map((m) => {
                    const isMine = isMyMatch(m)
                    return (
                      <div
                        key={m.id}
                        className={cn(
                          'rounded-tg border p-4',
                          isMine ? 'border-[var(--brand-accent-primary,#14B875)] border-2' : 'border-tg-border bg-transparent',
                        )}
                      >
                        <div className="flex items-center justify-between mb-3">
                          <span className="text-tg-muted text-xs font-semibold">
                            Корт {m.court_number ?? m.match_number}
                          </span>
                          {m.scheduled_time && (
                            <span className="text-tg-muted text-xs">
                              {formatTime(m.scheduled_time)}
                            </span>
                          )}
                        </div>
                        <div className="flex items-stretch justify-between gap-4 min-h-[2rem]">
                          <div className="flex flex-col justify-center gap-2 flex-1 min-w-0">
                            <p className="text-tg-text text-sm">
                              <span className="font-medium">{playerLabel(m.team1_player1)}</span>
                              <span className="text-tg-muted text-xs ml-1.5">{m.team1_player1?.level ?? '—'}</span>
                            </p>
                            <p className="text-tg-text text-sm">
                              <span className="font-medium">{playerLabel(m.team1_player2)}</span>
                              <span className="text-tg-muted text-xs ml-1.5">{m.team1_player2?.level ?? '—'}</span>
                            </p>
                          </div>
                          <div className="flex flex-col justify-center items-center shrink-0 px-2">
                            <span className="text-tg-muted text-xs font-semibold">vs</span>
                            {m.status === 'completed' && m.score_team1 != null && m.score_team2 != null && (
                              <span className="font-mono text-tg-accent text-xs mt-1">
                                {m.score_team1} : {m.score_team2}
                              </span>
                            )}
                          </div>
                          <div className="flex flex-col justify-center gap-2 flex-1 min-w-0 text-right">
                            <p className="text-tg-text text-sm">
                              <span className="font-medium">{playerLabel(m.team2_player1)}</span>
                              <span className="text-tg-muted text-xs ml-1.5">{m.team2_player1?.level ?? '—'}</span>
                            </p>
                            <p className="text-tg-text text-sm">
                              <span className="font-medium">{playerLabel(m.team2_player2)}</span>
                              <span className="text-tg-muted text-xs ml-1.5">{m.team2_player2?.level ?? '—'}</span>
                            </p>
                          </div>
                        </div>
                      </div>
                    )
                  })
              )}
            </div>
          )
        })()}

      </div>

      {/* Add Participant Modal */}
      {showAddParticipantModal && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50" onClick={() => setShowAddParticipantModal(false)}>
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
            onClick={e => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
            <h3 className="text-tg-text font-extrabold text-lg mb-4">Добавить участника</h3>
            <input
              type="text"
              placeholder="@username или имя"
              value={addParticipantInput}
              onChange={(e) => setAddParticipantInput(e.target.value)}
              className="w-full bg-tg-card border border-tg-border rounded-tg px-4 py-3 text-tg-text placeholder:text-tg-muted mb-4"
              autoFocus
            />
            <div className="mb-4">
              <p className="text-tg-muted text-sm font-medium mb-2">Уровень</p>
              <div className="flex flex-wrap gap-2">
                {PLAYER_LEVELS.map((lvl) => (
                  <button
                    key={lvl}
                    type="button"
                    onClick={() => setAddParticipantLevel(lvl)}
                    className={cn(
                      'px-3 py-1.5 rounded-tg text-sm font-semibold transition-colors',
                      addParticipantLevel === lvl
                        ? 'bg-tg-accent text-tg-btn-text'
                        : 'bg-tg-card border border-tg-border text-tg-text active:opacity-70',
                    )}
                  >
                    {lvl}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setShowAddParticipantModal(false)}
                className="flex-1 bg-tg-card text-tg-text font-bold text-sm py-3 rounded-tg border border-tg-border active:opacity-70"
              >
                Отмена
              </button>
              <button
                type="button"
                onClick={() => void handleSubmitAddParticipant()}
                disabled={!addParticipantInput.trim() || isAddingManualParticipant}
                className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isAddingManualParticipant ? 'Добавление...' : 'Добавить'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Start Tournament Modal (court numbers) */}
      {showStartModal && tournament && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50" onClick={() => setShowStartModal(false)}>
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
            onClick={e => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
            <h3 className="text-tg-text font-extrabold text-lg mb-1">Номера кортов</h3>
            <p className="text-tg-muted text-sm mb-4">
              Укажите номера кортов для каждой группы. Сильнейшие игроки — первая группа.
            </p>
            <div className="space-y-3 mb-6">
              {Array.from({ length: tournament.courts_count }, (_, i) => {
                const effective = startCourtNumbers.length === tournament.courts_count ? startCourtNumbers : Array.from({ length: tournament.courts_count }, (_, j) => j + 1)
                return (
                <div key={i} className="flex items-center justify-between gap-3">
                  <label className="text-tg-text text-sm font-medium shrink-0">
                    Группа {i + 1}
                    {i === 0 && <span className="text-tg-muted font-normal ml-1">(сильнейшие)</span>}
                  </label>
                  <select
                    value={effective[i] ?? i + 1}
                    onChange={(e) => {
                      const v = Number(e.target.value)
                      setStartCourtNumbers((prev) => {
                        const base = prev.length === tournament.courts_count ? prev : Array.from({ length: tournament.courts_count }, (_, j) => j + 1)
                        const next = [...base]
                        next[i] = v
                        return next
                      })
                    }}
                    className="bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2 text-tg-text text-sm outline-none focus:border-tg-accent/50 w-24"
                  >
                    {Array.from({ length: 12 }, (_, j) => j + 1).map((n) => (
                      <option key={n} value={n}>Корт {n}</option>
                    ))}
                  </select>
                </div>
              )})}
            </div>
            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setShowStartModal(false)}
                className="flex-1 bg-tg-card text-tg-text font-bold text-sm py-3 rounded-tg border border-tg-border active:opacity-70"
              >
                Отмена
              </button>
              <button
                type="button"
                onClick={() => {
                  const nums = startCourtNumbers.length === tournament.courts_count
                    ? startCourtNumbers
                    : Array.from({ length: tournament.courts_count }, (_, i) => i + 1)
                  if (new Set(nums).size !== nums.length) {
                    alert('Номера кортов должны быть разными')
                    return
                  }
                  startTournament(nums)
                }}
                disabled={isStarting}
                className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isStarting ? 'Запуск...' : 'Запустить'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Payment Modal */}
      {showPaymentModal && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50" onClick={() => setShowPaymentModal(false)}>
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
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

            <div className="bg-tg-card border border-tg-border rounded-tg p-4 mb-3 space-y-3">
              <div className="flex justify-between items-center">
                <span className="text-tg-text font-extrabold text-xl">{tournamentPrice} AED</span>
                <span className="text-tg-muted text-sm">Стоимость участия</span>
              </div>
              {wallet && wallet.balance > 0 && (
                <div className="flex justify-between items-center pt-2 border-t border-[rgba(142,142,147,0.3)]">
                  <span className="text-tg-text font-semibold">{wallet.balance_display}</span>
                  <span className="text-tg-muted text-sm flex items-center gap-1.5">
                    <Wallet className="h-4 w-4" strokeWidth={2} />
                    Ваш баланс
                  </span>
                </div>
              )}
            </div>

            {canPayFromWallet ? (
              <p className="text-tg-accent text-sm font-semibold text-center mb-5">
                Оплата будет списана с вашего баланса
              </p>
            ) : (
              <p className="text-tg-muted text-xs text-center mb-5">
                {wallet && wallet.balance > 0
                  ? 'Доплатите картой оставшуюся сумму'
                  : 'Оплатите участие картой, после чего вы будете записаны в турнир'}
              </p>
            )}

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
              ) : canPayFromWallet ? (
                <>
                  <Wallet className="h-5 w-5" strokeWidth={2} />
                  Списать с баланса ({tournamentPrice} AED)
                </>
              ) : (
                <>
                  <CreditCard className="h-5 w-5" />
                  Оплатить {payButtonAmount} AED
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
