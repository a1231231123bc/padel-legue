import { useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, MapPin, UserCheck, X } from 'lucide-react'
import { tournamentsApi, usersApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { formatDate } from '@/lib/utils'
import { tg } from '@/lib/telegram'

export function TournamentConfirmInvitePage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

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

  const { mutate: confirmWaitlist, isPending: isConfirming } = useMutation({
    mutationFn: () => tournamentsApi.confirmWaitlist(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      navigate(`/tournaments/${id}`, { replace: true })
    },
  })
  const { mutate: declineWaitlist, isPending: isDeclining } = useMutation({
    mutationFn: () => tournamentsApi.declineWaitlist(Number(id)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tournament', id] })
      navigate(`/tournaments/${id}`, { replace: true })
    },
  })

  const myParticipant = tournament?.participants?.find(p => p.user.id === me?.id) ?? null
  const isInvited = myParticipant?.status === 'invited'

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
    if (!window.confirm('Отказаться от места в турнире?')) return
    declineWaitlist()
  }

  return (
    <div className="flex flex-col min-h-full">
      <PageHeader title="Подтверждение участия" backTo={`/tournaments/${id}`} />

      <div className="px-4 flex flex-col gap-6 pb-8">
        <div className="bg-tg-accent/10 border border-tg-accent/30 rounded-[14px] p-4">
          <p className="text-tg-text text-base font-semibold leading-snug">
            Место освободилось! Вы приглашены в турнир.
          </p>
          <p className="text-tg-muted text-sm mt-2 leading-relaxed">
            Подтвердите участие, чтобы занять место в турнире.
          </p>
        </div>

        <div className="bg-tg-card rounded-[14px] p-4 border border-tg-border">
          <h2 className="text-tg-text font-semibold text-lg mb-3">{tournament.title}</h2>
          <div className="space-y-2 text-sm">
            <p className="text-tg-muted inline-flex items-center gap-2">
              <CalendarClock className="h-4 w-4 flex-shrink-0" strokeWidth={2} />
              {formatDate(tournament.date)} · {tournament.start_time?.slice(0, 5)}
            </p>
            {tournament.venue_name && (
              <p className="text-tg-muted inline-flex items-center gap-2">
                <MapPin className="h-4 w-4 flex-shrink-0" strokeWidth={2} />
                {tournament.venue_name}
              </p>
            )}
            <p className="text-tg-muted">
              {tournament.participant_count} / {tournament.max_participants} участников
            </p>
          </div>
        </div>

        <div className="flex flex-col gap-3 mt-2">
          <button
            onClick={handleConfirm}
            disabled={isConfirming || isDeclining}
            className="w-full py-4 rounded-[14px] font-bold text-base inline-flex items-center justify-center gap-2 bg-tg-accent text-[var(--brand-dark,#121438)] active:opacity-80 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <UserCheck className="h-5 w-5" strokeWidth={2.5} />
            {isConfirming ? 'Подтверждение...' : 'Да, участвую'}
          </button>
          <button
            onClick={handleDecline}
            disabled={isConfirming || isDeclining}
            className="w-full py-4 rounded-[14px] font-bold text-base inline-flex items-center justify-center gap-2 border border-red-500/50 text-red-500 bg-red-500/5 active:opacity-80 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <X className="h-5 w-5" strokeWidth={2.5} />
            {isDeclining ? 'Отказ...' : 'Нет, отказываюсь'}
          </button>
        </div>
      </div>
    </div>
  )
}
