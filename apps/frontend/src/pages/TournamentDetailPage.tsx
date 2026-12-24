import { useEffect, useMemo, useState } from 'react'
import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Clock, EllipsisVertical, Flag, LogOut, Megaphone, Play, Share2, Trash2, Trophy, UserCheck, UserPlus } from 'lucide-react'
import { Banknote, CreditCard, Gift, Wallet } from 'lucide-react'
import { courtsApi, tournamentsApi, usersApi, paymentsApiClient, type TournamentCheckoutResponse } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn, formatDate } from '@/lib/utils'
import { haptic, shareTournamentInvite, tg } from '@/lib/telegram'
import {
  formatLabel,
  PLAYER_LEVELS,
  STATUS_LABEL,
  STATUS_TEXT_CLASS,
  type Tab,
  formatMetaDate,
  formatParticipationPrice,
  withAlpha,
} from './tournament-detail/utils'
import { TournamentActionsMenu } from './tournament-detail/TournamentActionsMenu'
import { ParticipantsSection } from './tournament-detail/ParticipantsSection'
import { MatchesSection } from './tournament-detail/MatchesSection'
import { LeaderboardSection } from './tournament-detail/LeaderboardSection'
import { ChampionBanner } from './tournament-detail/ChampionBanner'
import { DeleteTournamentDialog } from '@/components/tournaments/DeleteTournamentDialog'
import { AddRound } from '@/components/bloom/AddRound'
import { LineupEditor } from '@/components/bloom/LineupEditor'
import { GroupTabs } from '@/components/bloom/LevelGroups'
import { groupTournament } from '@/lib/levelGroups'
import { BLOOM, isBloom } from '@/lib/theme'
import { ScoreEntryOption, readBloomOptions, type ScoreEntry } from '@/components/bloom/TournamentOptions'
import { GenderPicker, MixedRegistrationCard, mixedCounts, type Gender } from '@/components/bloom/MixedRegistration'
import { RulesConsent, useRules } from '@/components/bloom/RulesConsent'
import { BloomActionBar, bloomButtonClass } from '@/components/bloom/BloomActionBar'
import { BloomTournamentInfoCard } from '@/components/bloom/TournamentInfoCard'
import { LinkedText } from '@/components/ui/LinkedText'
import { freeGamesOn, useFreeGames } from '@/lib/freeGames'
import { LinkPayment } from '@/components/tournaments/LinkPayment'
import { tr } from '@/i18n'

// Online card payments (Ziina). An instance without a Ziina account builds
// with VITE_CARD_PAYMENTS=off: players then sign up and pay cash on site.
const CARD_PAYMENTS_ENABLED = import.meta.env.VITE_CARD_PAYMENTS !== 'off'

export function TournamentDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<Tab>('info')
  const [pickedGroup, setPickedGroup] = useState<number | null>(null)
  const [actionsOpen, setActionsOpen] = useState(false)
  const [isDescriptionExpanded, setIsDescriptionExpanded] = useState(false)
  const [showPaymentModal, setShowPaymentModal] = useState(false)
  // Bloom mixed pairs: ask for gender before joining when it isn't set.
  const [genderPromptOpen, setGenderPromptOpen] = useState(false)
  const [savingGender, setSavingGender] = useState(false)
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

  const { mutate: announce, isPending: isAnnouncing } = useMutation({
    mutationFn: () => tournamentsApi.announce(Number(id)),
    onSuccess: () => {
      haptic('success')
      window.alert(tr('Анонс опубликован в группе'))
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
    },
    onError: (e: unknown) => {
      haptic('error')
      const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      window.alert(typeof detail === 'string' ? detail : tr('Не удалось опубликовать анонс. Попробуйте ещё раз.'))
    },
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

  const usualPrice = tournament?.format_settings?.participation_price_aed
    ?? tournament?.format_settings?.participation_price
    ?? tournament?.format_settings?.entry_fee
    ?? tournament?.format_settings?.price_per_player
    ?? tournament?.format_settings?.price
  // An admin may have given this player a discount.
  const tournamentPrice = tournament?.my_price_aed ?? usualPrice
  const hasDiscount = tournamentPrice !== usualPrice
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
    enabled: hasTournamentPrice && tournament?.status === 'registration',
    staleTime: 30_000,
  })

  const amountFils = Number(tournamentPrice ?? 0) * 100
  const canPayFromWallet = !!(wallet && wallet.balance >= amountFils)
  const offersLink = hasTournamentPrice && !!tournament?.payment_link
  const canPayInApp = hasTournamentPrice
    && ((CARD_PAYMENTS_ENABLED && !tournament?.payment_link) || canPayFromWallet)
  const freeGames = useFreeGames(hasTournamentPrice)
  const freeGamesLeft = tournament ? freeGamesOn(freeGames, tournament.date) : 0
  const canUseFreeGame = hasTournamentPrice && freeGamesLeft > 0
  const paidWithFreeGame = !!tournament && !!freeGames?.used_for.includes(tournament.id)
  const rulesText = useRules()
  const walletApplyFils = wallet && wallet.balance > 0 ? Math.min(wallet.balance, amountFils) : 0
  const cardAmountFils = amountFils - walletApplyFils
  const payButtonAmount = canPayFromWallet
    ? tournamentPrice
    : walletApplyFils > 0
      ? (cardAmountFils / 100).toFixed(cardAmountFils % 100 === 0 ? 0 : 2)
      : tournamentPrice

  const { mutate: join, isPending: isJoining } = useMutation({
    mutationFn: async (cash: boolean | void) => {
      const joined = await tournamentsApi.join(tournament!.entry_code)
      // The place is taken either way; the choice can be made again on the page.
      if (cash) await paymentsApiClient.payInCash(tournament!.id).catch(() => undefined)
      return joined
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })

  /** Take the place first, so that nothing is charged when there is none left. */
  const takePlace = async (code: string, tournamentId: number) => {
    if (isParticipant) return true
    await tournamentsApi.join(code)
    const joined = await tournamentsApi.get(tournamentId)
    return joined.participants?.find((p) => p.user.id === me?.id)?.status === 'confirmed'
  }

  const { mutate: spendFreeGame, isPending: isUsingFreeGame } = useMutation({
    mutationFn: async () => {
      if (tournament && await takePlace(tournament.entry_code, tournament.id)) {
        await paymentsApiClient.spendFreeGame(tournament.id)
      }
    },
    onSuccess: () => {
      haptic('success')
      setShowPaymentModal(false)
    },
    onError: (e: unknown) => {
      haptic('error')
      const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      window.alert(typeof detail === 'string' ? detail : tr('Не удалось сохранить. Попробуйте ещё раз.'))
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      queryClient.invalidateQueries({ queryKey: ['free-games'] })
    },
  })

  const handlePayNow = async () => {
    if (!tournament) return
    setIsRedirectingToPayment(true)
    try {
      if (!await takePlace(tournament.entry_code, tournament.id)) {
        queryClient.invalidateQueries({ queryKey: ['tournament', id] })
        queryClient.invalidateQueries({ queryKey: ['tournaments'] })
        setShowPaymentModal(false)
        setIsRedirectingToPayment(false)
        return
      }
      let result: TournamentCheckoutResponse
      try {
        result = await paymentsApiClient.tournamentCheckout({
          tournament_id: tournament.id,
          amount: amountFils,
          tournament_code: tournament.entry_code,
        })
      } catch (payErr: unknown) {
        const axErr = payErr as { response?: { status?: number; data?: { detail?: string } }; message?: string }
        const code = axErr?.response?.status ?? '?'
        const detail = axErr?.response?.data?.detail ?? axErr?.message ?? 'Unknown'
        throw new Error(`Payments ${code}: ${detail}`)
      }

      if (result.status === 'paid_from_wallet' || result.status === 'already_paid') {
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
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['wallet'] })
      alert(`${tr('Ошибка')}: ${err instanceof Error ? err.message : tr('Попробуйте позже')}`)
    }
  }
  const { mutate: leave, isPending: isLeaving } = useMutation({
    // The server returns the money itself, if it is not too late.
    mutationFn: () => tournamentsApi.leave(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['wallet'] })
      queryClient.invalidateQueries({ queryKey: ['free-games'] })
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
  })

  const { mutate: cancelTournament, isPending: isCancelling } = useMutation({
    mutationFn: () => tournamentsApi.cancel(Number(id)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
  })
  const { mutate: finishAfterRound, isPending: isFinishing } = useMutation({
    mutationFn: () => tournamentsApi.finishAfterRound(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      window.alert(typeof detail === 'string' ? detail : tr('Не получилось завершить турнир'))
    },
  })
  const { mutate: finishNow, isPending: isFinishingNow } = useMutation({
    mutationFn: () => tournamentsApi.finishNow(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      queryClient.invalidateQueries({ queryKey: ['tournaments'] })
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      window.alert(typeof detail === 'string' ? detail : tr('Не получилось завершить турнир'))
    },
  })
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false)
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
  const { mutate: setScoreEntry, variables: pendingScoreEntry, isPending: isSavingScoreEntry } = useMutation({
    mutationFn: (value: ScoreEntry) => tournamentsApi.setScoreEntry(Number(id), value),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tournament', id] }),
    onError: () => window.alert(tr('Не удалось сохранить. Попробуйте ещё раз.')),
  })
  const walkoverMutation = useMutation({
    mutationFn: ({ matchId, winnerTeam }: { matchId: number; winnerTeam: 1 | 2 }) =>
      tournamentsApi.walkover(Number(id), matchId, winnerTeam),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
    },
    onError: (e: unknown) => {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? String(e)
      window.alert(`${tr('Не удалось объявить walkover')}: ${msg}`)
    },
  })

  const declareWalkover = (matchId: number, winnerTeam: 1 | 2) => {
    if (!window.confirm(tr('Объявить walkover? Команда-победитель получит проход дальше без счёта.'))) return
    walkoverMutation.mutate({ matchId, winnerTeam })
  }

  const currentTournament = tournament ?? null
  // A plain player can't run games, even their own (an admin with god mode off).
  const isOrganizer = currentTournament ? me?.id === currentTournament.organizer.id && me.role !== 'user' : false
  const isAdmin = me?.role === 'admin' || me?.role === 'superadmin'
  // In Bloom the admins run each other's games.
  const canManage = isOrganizer || (isBloom && isAdmin)
  const canModerateParticipants = !!currentTournament
    && (isOrganizer || isAdmin)
    && (currentTournament.status === 'draft' || currentTournament.status === 'registration')
  const canModerateMatches = !!currentTournament
    && (isOrganizer || isAdmin)
    && currentTournament.status === 'active'
  // The last result ends the game, so a mistake in it is found afterwards.
  const canCorrectScores = !!currentTournament
    && (isOrganizer || isAdmin)
    && (currentTournament.status === 'active' || currentTournament.status === 'completed')
  const canAddManualParticipant = canModerateParticipants
    && !!currentTournament
    && currentTournament.participant_count < currentTournament.max_participants
  const myParticipant = currentTournament?.participants?.find(p => p.user.id === me?.id) ?? null
  const isParticipant = !!myParticipant
  // Split by level: matches and table show one group, the viewer's own first.
  const groups = currentTournament?.level_groups ?? []
  const shownGroup = groups.find((g) => g.no === pickedGroup)
    ?? groups.find((g) => g.no === myParticipant?.group_no)
    ?? groups[0]
  const shownTournament = currentTournament && shownGroup
    ? groupTournament(currentTournament, shownGroup)
    : currentTournament
  const isWaitlisted = myParticipant?.status === 'waitlisted'
  const isInvited = myParticipant?.status === 'invited'
  const bloomOptions = readBloomOptions(currentTournament?.format_settings)
  const isMixed = isBloom && bloomOptions.mixedPairs
  const mixed = isMixed && currentTournament ? mixedCounts(currentTournament) : null
  const myGender = (me?.gender ?? null) as Gender | null
  // Mixed pairs: «full» means full for the viewer's own gender.
  const isFull = currentTournament
    ? mixed
      ? myGender === 'female'
        ? mixed.women >= mixed.half
        : myGender === 'male'
          ? mixed.men >= mixed.half
          : false
      : currentTournament.participant_count >= currentTournament.max_participants
    : false
  const statusLabel = STATUS_LABEL[currentTournament?.status ?? 'draft'] ?? STATUS_LABEL.draft
  const statusTextClass = STATUS_TEXT_CLASS[currentTournament?.status ?? 'draft'] ?? 'text-tg-muted'
  const canCancel = !!currentTournament && canManage && ['draft', 'registration', 'active'].includes(currentTournament.status)
  const canDeleteTournament = !!currentTournament && (isOrganizer || isAdmin)
  const canEditTournament = !!currentTournament && canManage && ['draft', 'registration'].includes(currentTournament.status)
  const availableTabs: Tab[] = useMemo(() => {
    const base: Tab[] = ['info']
    const hasMatches = (currentTournament?.matches?.length ?? 0) > 0
    const hasLeaderboard = (currentTournament?.leaderboard?.length ?? 0) > 0
    const isLive = currentTournament?.status === 'active'
      || currentTournament?.status === 'completed'
    if (isLive && hasMatches) {
      base.push('matches')
    }
    if (isLive && hasLeaderboard) {
      base.push('leaderboard')
    }
    return base
  }, [
    currentTournament?.status,
    currentTournament?.matches?.length,
    currentTournament?.leaderboard?.length,
  ])
  const venueMapsUrl = useMemo(() => {
    if (!currentTournament?.venue_name || !courts?.length) return null
    const venue = currentTournament.venue_name.trim().toLowerCase()
    const court = courts.find((item) => item.name.trim().toLowerCase() === venue)
    return court?.maps_url ?? null
  }, [currentTournament?.venue_name, courts])
  const hasLongDescription = (currentTournament?.description?.trim().length ?? 0) > 220

  // Bloom: organizers and admins get «Запуск турнира» in addition to their own
  // join/leave action, so they can still sign up for the tournament themselves.
  const bloomStartAction = isBloom && (isOrganizer || isAdmin) && currentTournament?.status === 'registration'
    ? { label: tr('Запуск турнира'), onClick: () => navigate(`/tournaments/${id}/start`) }
    : null

  const isRefundOver = !!currentTournament?.refund_until
    && Date.now() >= new Date(currentTournament.refund_until).getTime()
  const leaveConfirmText = !myParticipant?.paid
    ? isRefundOver && hasTournamentPrice && myParticipant?.status === 'confirmed'
      ? tr('Выйти из турнира?\nСрок бесплатной отмены прошёл: взнос не возвращается, а если вы его ещё не сдали, он остаётся к оплате.')
      : tr('Точно выйти из турнира?')
    : paidWithFreeGame
      ? isRefundOver
        ? tr('Выйти из турнира?\nСрок бесплатной отмены прошёл, бесплатная игра не вернётся.')
        : tr('Выйти из турнира?\nБесплатная игра вернётся к вам.')
    : isRefundOver
      ? tr('Выйти из турнира?\nСрок отказа с возвратом прошёл, оплата не вернётся.')
      : tr('Выйти из турнира?\nОплата будет зачислена на ваш баланс в приложении.')

  // Bloom: organizers and admins can end a running tournament early — the
  // round being played now becomes the last one.
  const bloomFinishAction = useMemo(() => {
    if (!isBloom || !(isOrganizer || isAdmin) || !currentTournament) return null
    if (currentTournament.status !== 'active' || currentTournament.format === 'single_elimination') return null
    const matches = currentTournament.matches ?? []
    if (matches.length === 0) return null
    const playable = (m: (typeof matches)[number]) =>
      m.team1_player1 != null && m.team1_player2 != null && m.team2_player1 != null && m.team2_player2 != null
    const settings = currentTournament.format_settings
    const buildsRounds = (format: string) => format === 'mexicano' || format === 'king_of_court' || format === 'escalera'
    // Level groups play at their own pace, so each has its own current round.
    const parts = currentTournament.level_groups?.length
      ? currentTournament.level_groups.map((g) => ({
          matches: matches.filter((m) => m.group_no === g.no),
          planned: buildsRounds(g.format) ? Number(g.rounds ?? NaN) : NaN,
        }))
      : [{ matches, planned: buildsRounds(currentTournament.format) ? Number(settings?.rounds) : NaN }]
    const states = parts.filter((p) => p.matches.length > 0).map((p) => {
      const last = Math.max(...p.matches.map((m) => m.round))
      const unfinished = p.matches.filter((m) => playable(m) && m.status !== 'completed').map((m) => m.round)
      const current = unfinished.length > 0 ? Math.min(...unfinished) : last
      return { current, more: last > current || p.planned > current }
    })
    if (!states.some((s) => s.more)) {
      // The last round is on. If it isn't played to the end, the game would
      // stay open: finish it with the scores that are in.
      const missing = matches.filter((m) => playable(m) && m.status !== 'completed')
      if (missing.length === 0 || !matches.some((m) => m.status === 'completed')) return null
      return {
        label: tr('Завершить игру'),
        onClick: () => {
          const question = tr('Матчей без счёта: {n}. Они удалятся, и игра завершится с тем счётом, что уже внесён. Продолжить?', { n: missing.length })
          if (!window.confirm(question)) return
          finishNow()
        },
        disabled: isFinishingNow,
      }
    }
    const currentRound = Math.max(...states.map((s) => s.current))
    const sameRound = states.every((s) => s.current === currentRound)
    return {
      label: sameRound ? tr('Завершить после раунда {n}', { n: currentRound }) : tr('Завершить после текущих раундов'),
      onClick: () => {
        const question = sameRound
          ? tr('Раунд {n} станет последним, следующие раунды не будут сыграны. Продолжить?', { n: currentRound })
          : tr('Каждая группа доиграет свой текущий раунд, следующие не будут сыграны. Продолжить?')
        if (!window.confirm(question)) return
        finishAfterRound()
      },
      disabled: isFinishing,
    }
  }, [isOrganizer, isAdmin, currentTournament, finishAfterRound, isFinishing, finishNow, isFinishingNow])

  const primaryAction = useMemo(() => {
    if (!currentTournament) return null

    if (canManage && currentTournament.status === 'draft') {
      return {
        label: tr('Открыть регистрацию'),
        icon: Play,
        onClick: () => openReg(),
        disabled: isOpening,
        tone: 'accent' as const,
      }
    }

    // Bloom has its own «Запуск турнира» button, next to the organizer's join/leave.
    if (!isBloom && isOrganizer && currentTournament.status === 'registration' && isFull) {
      const isSocialGames = currentTournament.format === 'social_games'
      const startAction = {
        label: tr('Запустить турнир'),
        icon: Play,
        onClick: () => {
          setStartCourtNumbers(Array.from({ length: currentTournament.courts_count }, (_, i) => i + 1))
          setShowStartModal(true)
        },
        disabled: isStarting,
        tone: 'accent' as const,
      }
      const closeAction = {
        label: tr('Закрыть регистрацию'),
        icon: Flag,
        onClick: () => {
          if (!window.confirm(tr('Закрыть регистрацию и сформировать сетку? После этого новые участники добавляться не смогут.'))) return
          closeRegistration()
        },
        disabled: isClosingRegistration,
        tone: 'accent' as const,
      }
      return isSocialGames ? startAction : closeAction
    }

    if (isInvited && currentTournament.status === 'registration') {
      return {
        label: tr('Подтвердить участие'),
        icon: UserCheck,
        onClick: () => navigate(`/tournaments/${id}/confirm-invite`),
        disabled: false,
        tone: 'accent' as const,
      }
    }

    if (isWaitlisted && currentTournament.status === 'registration') {
      return {
        label: tr('Выйти из листа ожидания'),
        icon: LogOut,
        onClick: () => {
          if (!window.confirm(tr('Выйти из листа ожидания?'))) return
          leave()
        },
        disabled: isLeaving,
        tone: 'secondary' as const,
      }
    }

    if (currentTournament.status === 'registration' && !isParticipant && !isFull) {
      return {
        label: isBloom ? tr('Записаться') : tr('Присоединиться'),
        icon: UserPlus,
        onClick: () => {
          if (isMixed && !myGender) {
            setGenderPromptOpen(true)
            return
          }
          if (hasTournamentPrice || rulesText) {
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
        label: isBloom ? tr('Встать в лист ожидания') : tr('В лист ожидания'),
        icon: Clock,
        onClick: () => join(),
        disabled: isJoining,
        tone: isBloom ? ('secondary' as const) : ('accent' as const),
      }
    }

    if (isParticipant && !isWaitlisted && !isInvited && currentTournament.status === 'registration') {
      const leaveAction = {
        label: tr('Выйти из турнира'),
        icon: LogOut,
        onClick: () => {
          if (window.confirm(leaveConfirmText)) leave()
        },
        disabled: isLeaving,
        tone: 'secondary' as const,
      }
      // Joined through the bot and has not paid yet. With cash only and not
      // enough on the balance there is nothing to pay in the app, so leaving
      // stays the main action.
      if ((canPayInApp || canUseFreeGame) && myParticipant?.paid === false) {
        return {
          label: canUseFreeGame
            ? tr('Использовать бесплатную игру')
            : CARD_PAYMENTS_ENABLED && !canPayFromWallet ? tr('Оплатить') : tr('Оплатить с баланса'),
          icon: canUseFreeGame ? Gift : CreditCard,
          onClick: () => {
            try { tg()?.MainButton?.hide?.() } catch { /* ignore */ }
            requestAnimationFrame(() => setShowPaymentModal(true))
          },
          disabled: false,
          tone: 'accent' as const,
          secondary: leaveAction,
        }
      }
      return leaveAction
    }

    return null
  }, [
    id,
    currentTournament,
    isOrganizer,
    canManage,
    isFull,
    hasTournamentPrice,
    canPayInApp,
    canPayFromWallet,
    canUseFreeGame,
    rulesText,
    myParticipant,
    leaveConfirmText,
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
    isAdmin,
    isMixed,
    myGender,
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
      // Bloom draws its own canvas-style button in the page.
      if (isBloom) {
        mainButton.hide?.()
        return
      }

      const canUseMainButton =
        typeof mainButton.setParams === 'function'
        && typeof mainButton.show === 'function'
        && typeof mainButton.hide === 'function'
        && typeof mainButton.onClick === 'function'
        && typeof mainButton.offClick === 'function'

      if (!canUseMainButton) {
        return
      }

      if (!currentTournament || !primaryAction || showPaymentModal || showAddParticipantModal || genderPromptOpen) {
        mainButton.hide()
        return
      }

      const styles = getComputedStyle(document.documentElement)
      // Telegram's MainButton is native, CSS variables don't reach it.
      const accentLight = isBloom ? BLOOM.accent : '#14B875'
      const accentDark = isBloom ? BLOOM.accent : '#8EEFA4'
      const fallbackDark = '#121438'
      const colorScheme = webapp?.colorScheme ?? 'dark'
      const primaryColor = isBloom ? BLOOM.fill : colorScheme === 'dark' ? accentDark : accentLight
      const secondaryColor = styles.getPropertyValue('--tg-secondary').trim() || '#1a1d24'
      const accentTextColor = isBloom
        ? BLOOM.onAccent
        : styles.getPropertyValue('--brand-dark').trim()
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
  }, [currentTournament, primaryAction, showPaymentModal, showAddParticipantModal, genderPromptOpen])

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
      alert(tr('Не удалось открыть шаринг. Скопируйте код турнира: ') + currentTournament.entry_code)
    }
  }

  function handleAnnounce() {
    const question = currentTournament?.announced
      ? tr('Отправить анонс в группу ещё раз? Прежний пост бот удалит.')
      : tr('Отправить анонс этой игры в группу?')
    if (window.confirm(question)) announce()
  }

  function handleKickParticipant(userId: number, firstName: string) {
    const ok = window.confirm(tr('Удалить {name} из турнира?', { name: firstName }))
    if (!ok) return
    kickParticipant(userId)
  }

  function handleRemoveParticipant(p: { user: { id: number; first_name: string } }) {
    const isSelfOrganizer = p.user.id === currentTournament?.organizer.id && me?.id === p.user.id
    if (isSelfOrganizer) {
      const ok = window.confirm(tr('Выйти из турнира?'))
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

    // Only «@name» is a username: «Raheel» or «Michael» are plain names.
    const payload = /^@[a-zA-Z0-9_]{4,32}$/.test(value)
      ? { username: value.slice(1), level: addParticipantLevel }
      : { name: value, level: addParticipantLevel }

    try {
      await addManualParticipant(payload)
      setShowAddParticipantModal(false)
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      alert(detail || tr('Не удалось добавить участника'))
    }
  }

  async function handleCopyCode() {
    if (!currentTournament) return
    try {
      await navigator.clipboard.writeText(currentTournament.entry_code)
      haptic('success')
    } catch {
      haptic('error')
      alert(`${tr('Код турнира')}: ${currentTournament.entry_code}`)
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
  if (!currentTournament) return <div className="p-4 text-tg-muted text-sm">{tr('Турнир не найден')}</div>

  return (
    <div className="flex flex-col min-h-full relative">
      <TournamentActionsMenu
        open={actionsOpen}
        onClose={() => setActionsOpen(false)}
        entryCode={currentTournament.entry_code}
        onCopyCode={() => void handleCopyCode()}
        canLeave={
          isParticipant && !isWaitlisted && !isInvited
          && currentTournament.status === 'registration'
        }
        isLeaving={isLeaving}
        leaveConfirmText={leaveConfirmText}
        onLeave={leave}
        canEdit={canEditTournament}
        onEdit={() => navigate(`/tournaments/${currentTournament.id}/edit`)}
        canCancel={canCancel}
        isCancelling={isCancelling}
        onCancel={cancelTournament}
        canDelete={canDeleteTournament}
        onDelete={() => setDeleteDialogOpen(true)}
      />
      {deleteDialogOpen && (
        <DeleteTournamentDialog
          tournament={currentTournament}
          onClose={() => setDeleteDialogOpen(false)}
          onDeleted={() => navigate('/tournaments', { replace: true })}
        />
      )}

      <div className="bg-tg-bg">
        <PageHeader title="" backTo="/tournaments" className="pt-0 pb-0" />

        <div className="px-4 pb-2">
          <div>
            <div className="flex items-start gap-3">
              <div className="flex-1 min-w-0">
                <h1
                  className="bloom-title text-tg-text font-semibold text-[35px] leading-[1.14] pb-1 overflow-hidden [display:-webkit-box] [-webkit-line-clamp:2] [-webkit-box-orient:vertical]"
                >
                  {currentTournament.title}
                </h1>
              </div>
              <div className="inline-flex items-center gap-2 flex-shrink-0">
                {currentTournament.status !== 'cancelled' && (
                  <button
                    onClick={handleShareTournament}
                    className={isBloom ? 'w-11 h-11 rounded-full border-[1.5px] border-[#6E3A4C] inline-flex items-center justify-center text-tg-text active:opacity-70' : 'w-9 h-9 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70'}
                    aria-label={tr('Поделиться турниром')}
                  >
                    <Share2 className="h-4 w-4" strokeWidth={2} />
                  </button>
                )}
                <button
                  onClick={() => setActionsOpen((prev) => !prev)}
                  className={isBloom ? 'w-11 h-11 rounded-full border-[1.5px] border-[#6E3A4C] inline-flex items-center justify-center text-tg-text active:opacity-70' : 'w-9 h-9 rounded-full bg-white/7 border border-tg-border inline-flex items-center justify-center text-tg-muted active:opacity-70'}
                  aria-label={tr('Действия турнира')}
                >
                  <EllipsisVertical className="h-4 w-4" strokeWidth={2} />
                </button>
              </div>
            </div>

            {isBloom ? (
              <div className="mt-2.5 flex items-center gap-3 flex-wrap">
                <span className="inline-flex px-3.5 py-1 rounded-full bg-[#5E2A3C] text-tg-text text-[14px] font-semibold">
                  {tr(statusLabel)}
                </span>
                <span className="text-[14px] text-tg-muted">
                  {currentTournament.participant_count} / {currentTournament.max_participants} {tr('участников')}
                  {currentTournament.waitlist_count > 0 && ` · ${currentTournament.waitlist_count} ${tr('в ожидании')}`}
                </span>
              </div>
            ) : (
            <p className={cn('text-[16px] font-semibold leading-tight mt-2', statusTextClass)}>
              {tr(statusLabel)}
            </p>
            )}
            {!isBloom && (
            <p className="text-[16px] text-tg-muted leading-tight mt-1">
              {currentTournament.participant_count} / {currentTournament.max_participants} {tr('участников')}
              {currentTournament.waitlist_count > 0 && (
                <span className="ml-2 text-tg-accent font-semibold">+{currentTournament.waitlist_count} {tr('в ожидании')}</span>
              )}
            </p>
            )}

            <ChampionBanner tournament={currentTournament} />
          </div>

          {isBloom ? (
            <BloomTournamentInfoCard
              date={formatMetaDate(currentTournament.date).replace(/\//g, '.')}
              time={currentTournament.start_time.slice(0, 5)}
              format={formatLabel(currentTournament)}
              levels={`${currentTournament.min_level} / ${currentTournament.max_level}`}
              venue={currentTournament.venue_name || tr('Локация не указана')}
              price={hasDiscount ? `${tournamentPrice} AED` : formatParticipationPrice(currentTournament.format_settings)}
              onVenueClick={venueMapsUrl ? handleOpenVenueMap : undefined}
            />
          ) : (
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
                {formatLabel(currentTournament)} <span className="text-[14px] leading-none opacity-80 mx-1">•</span> {currentTournament.min_level} / {currentTournament.max_level}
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
                  {currentTournament.venue_name || tr('Локация не указана')}
                </button>
              ) : (
                <p className="text-[16px] text-tg-muted leading-snug mt-2">
                  {currentTournament.venue_name || tr('Локация не указана')}
                </p>
              )}
            </div>
          </div>
          )}

          {canManage && currentTournament.status === 'registration' && (
            <button
              type="button"
              disabled={isAnnouncing}
              onClick={handleAnnounce}
              className={cn(
                'mt-4 inline-flex items-center justify-center gap-2 disabled:opacity-50',
                isBloom
                  ? bloomButtonClass('secondary', 'md')
                  : 'w-full h-11 rounded-tg border border-tg-border text-tg-text text-[15px] font-semibold active:opacity-70',
              )}
            >
              <Megaphone className="h-4 w-4 flex-shrink-0" strokeWidth={2} />
              {isAnnouncing
                ? tr('Публикуем…')
                : currentTournament.announced ? tr('Опубликовать в группу ещё раз') : tr('Опубликовать в группу')}
            </button>
          )}

          {isMixed && ['draft', 'registration'].includes(currentTournament.status) && (
            <MixedRegistrationCard tournament={currentTournament} />
          )}
          {isMixed && currentTournament.status === 'registration' && !isParticipant && isFull && myGender && mixed && (
            <p className="mt-2 text-center text-[13px] text-tg-muted">
              {tr(myGender === 'female' ? tr('Места для девушек заняты. Вы будете {n}-м в очереди') : tr('Места для парней заняты. Вы будете {n}-м в очереди'), {
                n: (myGender === 'female' ? mixed.womenWaiting : mixed.menWaiting) + 1,
              })}
            </p>
          )}

          {currentTournament.description && (
            <div className="mt-4">
              <p
                className={cn(
                  'text-tg-text text-sm leading-relaxed whitespace-pre-line',
                  !isDescriptionExpanded && hasLongDescription && 'overflow-hidden [display:-webkit-box] [-webkit-line-clamp:4] [-webkit-box-orient:vertical]',
                )}
              >
                <LinkedText text={currentTournament.description} />
              </p>
              {hasLongDescription && (
                <button
                  type="button"
                  onClick={() => setIsDescriptionExpanded((prev) => !prev)}
                  className="mt-2 text-sm font-semibold text-tg-accent active:opacity-70"
                >
                  {isDescriptionExpanded ? tr('Свернуть') : tr('Читать далее...')}
                </button>
              )}
            </div>
          )}

        </div>

        {currentTournament.payment_link && tournamentPrice
          && myParticipant?.status === 'confirmed' && myParticipant.paid === false
          && currentTournament.status !== 'cancelled' && (
          <div className="px-4 mt-5">
            <LinkPayment
              tournamentId={currentTournament.id}
              price={Number(tournamentPrice)}
              discounted={hasDiscount}
              link={currentTournament.payment_link}
              inReview={!!myParticipant.payment_review}
              paysCash={!!myParticipant.pays_cash}
            />
          </div>
        )}
        {availableTabs.length > 1 ? (
          <div className={cn('px-4 mt-4 mb-3 flex items-center justify-between gap-3', isBloom && 'mx-4 px-0 mt-5 border-b border-[#6E3A4C]')}>
            <div className={cn('flex items-center min-w-0', isBloom ? 'gap-[26px]' : 'gap-5')}>
              {availableTabs.map(t => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={cn(
                    isBloom ? 'text-[18px] font-semibold py-2.5 -mb-px border-b-2 transition-colors' : 'text-base font-semibold pb-1 border-b-2 transition-colors',
                    tab === t
                      ? 'text-tg-accent border-tg-accent'
                      : isBloom ? 'text-tg-muted border-transparent' : 'text-tg-text/75 border-transparent',
                  )}
                >
                  {t === 'info' ? tr('Участники') : t === 'matches' ? tr('Матчи') : tr('Лидерборд')}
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
                {isAddingManualParticipant ? tr('Добавление...') : tr('Добавить')}
              </button>
            )}
          </div>
        ) : (
          <div className="px-4 mt-4 mb-3 flex items-center justify-between gap-3">
            <h2 className={isBloom ? 'text-[20px] font-bold text-tg-text' : 'text-[18px] font-semibold text-tg-text'}>
              {tr('Участники')}{isBloom && currentTournament.participant_count > 0 ? ` · ${currentTournament.participant_count}` : ''}
            </h2>
            {canAddManualParticipant && (
              <button
                type="button"
                onClick={() => void handleOpenAddParticipantModal()}
                disabled={isAddingManualParticipant}
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-tg-accent whitespace-nowrap active:opacity-70 disabled:opacity-50"
              >
                <UserPlus className="h-4 w-4" strokeWidth={2} />
                {isAddingManualParticipant ? tr('Добавление...') : tr('Добавить')}
              </button>
            )}
          </div>
        )}
      </div>

      {/* Tab content */}
      <div className="px-4 pb-6">
        {tab === 'info' && (
          <ParticipantsSection
            tournament={currentTournament}
            isInvited={isInvited}
            isOrganizer={isOrganizer}
            canMessageParticipants={isOrganizer || isAdmin}
            hasTournamentPrice={hasTournamentPrice}
            canModerateParticipants={canModerateParticipants}
            isKickingParticipant={isKickingParticipant}
            isLeaving={isLeaving}
            onOpenParticipantChat={handleOpenParticipantChat}
            onRemoveParticipant={handleRemoveParticipant}
            onKickParticipant={handleKickParticipant}
          />
        )}

        {(tab === 'matches' || tab === 'leaderboard') && shownGroup && (
          <GroupTabs groups={groups} value={shownGroup.no} onChange={setPickedGroup} />
        )}

        {tab === 'matches' && isBloom && canModerateMatches && (
          <div className="mb-4">
            <ScoreEntryOption
              value={isSavingScoreEntry && pendingScoreEntry ? pendingScoreEntry : bloomOptions.scoreEntry}
              onChange={(v) => !isSavingScoreEntry && setScoreEntry(v)}
            />
          </div>
        )}

        {tab === 'matches' && currentTournament && (
          <MatchesSection
            key={shownGroup?.no}
            tournament={shownTournament ?? currentTournament}
            myUserId={me?.id}
            canModerate={canModerateMatches}
            canCorrectScores={canCorrectScores}
            participantsEnterScores={isBloom ? bloomOptions.scoreEntry === 'participants' : undefined}
            onWalkover={declareWalkover}
          />
        )}
        {isBloom && tab === 'matches' && currentTournament && canModerateMatches && (
          <LineupEditor
            key={`lineup-${shownGroup?.no}`}
            tournament={shownTournament ?? currentTournament}
            groupNo={shownGroup?.no}
          />
        )}
        {isBloom && tab === 'matches' && currentTournament && canCorrectScores && (
          <AddRound
            key={`add-${shownGroup?.no}`}
            tournament={shownTournament ?? currentTournament}
            groupNo={shownGroup?.no}
          />
        )}

        {tab === 'leaderboard' && currentTournament && (
          <LeaderboardSection tournament={shownTournament ?? currentTournament} myUserId={me?.id} />
        )}

        {tab === 'info' && canDeleteTournament && (
          <button
            type="button"
            onClick={() => setDeleteDialogOpen(true)}
            className="mt-6 w-full min-h-[44px] inline-flex items-center justify-center gap-2 text-sm font-semibold text-red-400 active:opacity-70"
          >
            <Trash2 className="h-4 w-4" strokeWidth={2} />
            {tr('Удалить турнир')}
          </button>
        )}
      </div>

      {/* Bloom: gender prompt for mixed-pairs tournaments */}
      {bloomFinishAction && !primaryAction && !bloomStartAction && (
        <BloomActionBar
          label={bloomFinishAction.label}
          tone="secondary"
          onClick={bloomFinishAction.onClick}
          disabled={bloomFinishAction.disabled}
        />
      )}
      {isBloom && (primaryAction || bloomStartAction) && !showPaymentModal && !showAddParticipantModal && !genderPromptOpen && (
        bloomStartAction ? (
          <BloomActionBar
            label={bloomStartAction.label}
            tone="accent"
            onClick={bloomStartAction.onClick}
            secondary={primaryAction ?? undefined}
          />
        ) : primaryAction ? (
          <BloomActionBar
            label={primaryAction.label}
            tone={primaryAction.tone}
            onClick={primaryAction.onClick}
            disabled={primaryAction.disabled}
            secondary={'secondary' in primaryAction ? primaryAction.secondary : undefined}
          />
        ) : null
      )}
      {genderPromptOpen && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50" onClick={() => setGenderPromptOpen(false)}>
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
            onClick={e => e.stopPropagation()}
          >
            <p className="text-tg-text font-semibold text-lg mb-1">{tr('В этом турнире микс-пары')}</p>
            <p className="text-tg-muted text-sm mb-4">
              {tr('В каждой паре девушка и парень, места делятся поровну. Укажите, за кого вы играете. Это сохранится в профиле.')}
            </p>
            <GenderPicker
              value={myGender}
              disabled={savingGender}
              onChange={async (g) => {
                setSavingGender(true)
                try {
                  await usersApi.updateMe({ gender: g })
                  await queryClient.invalidateQueries({ queryKey: ['me'] })
                  setGenderPromptOpen(false)
                  if (hasTournamentPrice) {
                    try { tg()?.MainButton?.hide?.() } catch { /* ignore */ }
                    requestAnimationFrame(() => setShowPaymentModal(true))
                  } else {
                    join()
                  }
                } catch {
                  alert(tr('Не удалось сохранить. Попробуйте ещё раз'))
                } finally {
                  setSavingGender(false)
                }
              }}
            />
          </div>
        </div>
      )}

      {/* Add Participant Modal */}
      {showAddParticipantModal && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50" onClick={() => setShowAddParticipantModal(false)}>
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
            onClick={e => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
            <h3 className="text-tg-text font-extrabold text-lg mb-4">{tr('Добавить участника')}</h3>
            <input
              type="text"
              placeholder={tr('@username или имя')}
              value={addParticipantInput}
              onChange={(e) => setAddParticipantInput(e.target.value)}
              className="w-full bg-tg-card border border-tg-border rounded-tg px-4 py-3 text-tg-text placeholder:text-tg-muted mb-4"
              autoFocus
            />
            <div className="mb-4">
              <p className="text-tg-muted text-sm font-medium mb-2">{tr('Уровень')}</p>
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
                {tr('Отмена')}
              </button>
              <button
                type="button"
                onClick={() => void handleSubmitAddParticipant()}
                disabled={!addParticipantInput.trim() || isAddingManualParticipant}
                className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isAddingManualParticipant ? tr('Добавление...') : tr('Добавить')}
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
            <h3 className="text-tg-text font-extrabold text-lg mb-1">{tr('Номера кортов')}</h3>
            <p className="text-tg-muted text-sm mb-4">
              {tr('Укажите номера кортов для каждой группы. Сильнейшие игроки — первая группа.')}
            </p>
            <div className="space-y-3 mb-6">
              {Array.from({ length: tournament.courts_count }, (_, i) => {
                const effective = startCourtNumbers.length === tournament.courts_count ? startCourtNumbers : Array.from({ length: tournament.courts_count }, (_, j) => j + 1)
                return (
                <div key={i} className="flex items-center justify-between gap-3">
                  <label className="text-tg-text text-sm font-medium shrink-0">
                    {tr('Группа')} {i + 1}
                    {i === 0 && <span className="text-tg-muted font-normal ml-1">{tr('(сильнейшие)')}</span>}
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
                      <option key={n} value={n}>{tr('Корт')} {n}</option>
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
                {tr('Отмена')}
              </button>
              <button
                type="button"
                onClick={() => {
                  const nums = startCourtNumbers.length === tournament.courts_count
                    ? startCourtNumbers
                    : Array.from({ length: tournament.courts_count }, (_, i) => i + 1)
                  if (new Set(nums).size !== nums.length) {
                    alert(tr('Номера кортов должны быть разными'))
                    return
                  }
                  startTournament(nums)
                }}
                disabled={isStarting}
                className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isStarting ? tr('Запуск...') : tr('Запустить')}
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
                {canPayInApp
                  ? <CreditCard className="h-6 w-6 text-tg-accent" />
                  : <UserPlus className="h-6 w-6 text-tg-accent" />}
              </div>
              <div>
                <h3 className="text-tg-text font-extrabold text-lg">{canPayInApp ? tr('Оплата участия') : tr('Запись на турнир')}</h3>
                <p className="text-tg-muted text-sm">{tr('Турнир')}: {tournament?.title}</p>
              </div>
            </div>

            {hasTournamentPrice && <div className="bg-tg-card border border-tg-border rounded-tg p-4 mb-3 space-y-3">
              <div className="flex justify-between items-center">
                <span className="text-tg-text font-extrabold text-xl">{tournamentPrice} AED</span>
                <span className="text-tg-muted text-sm">{tr('Стоимость участия')}</span>
              </div>
              {wallet && wallet.balance > 0 && (
                <div className="flex justify-between items-center pt-2 border-t border-[rgba(142,142,147,0.3)]">
                  <span className="text-tg-text font-semibold">{wallet.balance_display}</span>
                  <span className="text-tg-muted text-sm flex items-center gap-1.5">
                    <Wallet className="h-4 w-4" strokeWidth={2} />
                    {tr('Ваш баланс')}
                  </span>
                </div>
              )}
            </div>}

            {canUseFreeGame && (
              <>
                <button
                  onClick={() => spendFreeGame()}
                  disabled={isUsingFreeGame || isRedirectingToPayment || isJoining}
                  className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mb-2 flex items-center justify-center gap-2"
                >
                  <Gift className="h-5 w-5" strokeWidth={2} />
                  {tr('Использовать бесплатную игру')}
                </button>
                <p className="text-tg-muted text-xs text-center mb-5">
                  {tr('Взнос платить не нужно. Осталось бесплатных игр: {n}', { n: freeGamesLeft })}
                </p>
              </>
            )}

            {!hasTournamentPrice || canUseFreeGame ? null : canPayFromWallet ? (
              <p className="text-tg-accent text-sm font-semibold text-center mb-5">
                {tr('Оплата будет списана с вашего баланса')}
              </p>
            ) : !canPayInApp ? (
              <p className="text-tg-muted text-xs text-center mb-5">
                {currentTournament.payment_link
                  ? tr('Место закрепится за вами. Ссылка на оплату появится сразу после записи.')
                  : tr('Оплата наличными на месте, у организатора турнира')}
              </p>
            ) : (
              <p className="text-tg-muted text-xs text-center mb-5">
                {wallet && wallet.balance > 0
                  ? tr('Доплатите картой оставшуюся сумму')
                  : tr('Место закрепится за вами, затем откроется оплата картой')}
              </p>
            )}

            {canPayInApp && !canUseFreeGame && currentTournament.refund_deadline_hours > 0 && (
              <p className="text-tg-muted text-xs text-center -mt-3 mb-5">
                {tr('Если откажетесь позже чем за {n} ч до начала, оплата не вернётся', { n: currentTournament.refund_deadline_hours })}
              </p>
            )}

            {canPayInApp && (
              <button
                onClick={handlePayNow}
                disabled={isRedirectingToPayment || isUsingFreeGame}
                className={cn(
                  'w-full font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mb-3 flex items-center justify-center gap-2',
                  canUseFreeGame ? 'bg-tg-card border border-tg-accent text-tg-accent' : 'bg-tg-accent text-tg-btn-text',
                )}
              >
                {isRedirectingToPayment ? (
                  <>
                    <div className="w-5 h-5 border-2 border-tg-btn-text/30 border-t-tg-btn-text rounded-full animate-spin" />
                    {tr('Оплата и запись...')}
                  </>
                ) : canPayFromWallet ? (
                  <>
                    <Wallet className="h-5 w-5" strokeWidth={2} />
                    {tr('Списать с баланса')} ({tournamentPrice} AED)
                  </>
                ) : (
                  <>
                    <CreditCard className="h-5 w-5" />
                    {tr('Оплатить')} {payButtonAmount} AED
                  </>
                )}
              </button>
            )}

            <RulesConsent paying={canPayInApp} className="mb-3" />

            {isParticipant ? (
              <p className="text-tg-muted text-xs text-center mb-3">
                {tr('Вы уже записаны. Оплатить можно наличными на месте.')}
              </p>
            ) : (
              <>
              <button
                onClick={() => {
                  setShowPaymentModal(false)
                  join(canPayInApp && offersLink)
                }}
                disabled={isJoining || isUsingFreeGame}
                className={cn(
                  'w-full font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mb-3 flex items-center justify-center gap-2',
                  canPayInApp || canUseFreeGame ? 'bg-tg-card border border-tg-accent text-tg-accent' : 'bg-tg-accent text-tg-btn-text',
                )}
              >
                <UserPlus className="h-5 w-5" />
                {canPayInApp
                  ? tr('Записаться, оплачу на месте')
                  : offersLink
                    ? tr('Записаться, оплачу по ссылке')
                    : canUseFreeGame ? tr('Записаться, оплачу на месте') : tr('Записаться')}
              </button>
              {offersLink && !canPayInApp && (
                <button
                  onClick={() => {
                    setShowPaymentModal(false)
                    join(true)
                  }}
                  disabled={isJoining || isUsingFreeGame}
                  className="w-full font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mb-3 flex items-center justify-center gap-2 bg-tg-card border border-tg-accent text-tg-accent"
                >
                  <Banknote className="h-5 w-5" />
                  {tr('Записаться, оплачу наличными')}
                </button>
              )}
              </>
            )}

            <button
              onClick={() => setShowPaymentModal(false)}
              className="w-full bg-tg-card text-tg-text font-bold text-sm py-3 rounded-3xl active:opacity-70"
            >
              {tr('Отмена')}
            </button>
          </div>
        </div>
      )}

    </div>
  )
}
