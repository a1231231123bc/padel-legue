import { useEffect, useRef, useState } from 'react'
import { useParams, useSearchParams, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Volleyball } from 'lucide-react'
import { paymentsApiClient, tournamentsApi } from '@/lib/api'
import { tg } from '@/lib/telegram'
import { tr } from '@/i18n'

const AUTO_REDIRECT_MS = 3000
const INITIAL_POLL_DELAY_MS = 1500
const MIN_POLL_INTERVAL_MS = 800
const MAX_POLL_INTERVAL_MS = 5000
const POLL_BACKOFF_FACTOR = 1.4
const MAX_POLL_ATTEMPTS = 18  // ≈ 60s total with backoff

export function PaymentSuccessPage() {
  const { id } = useParams<{ id: string }>()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const intentId = params.get('intent')
  const tournamentCodeFromUrl = params.get('tournament')?.trim().toUpperCase() || null
  const joinedRef = useRef(false)
  const [tournamentId, setTournamentId] = useState<number | null>(null)
  // The payment came too late to cover the fee and was kept on the balance.
  const [toBalance, setToBalance] = useState(false)

  useEffect(() => {
    try { tg()?.MainButton?.hide?.() } catch { /* MainButton only on tournament detail */ }
  }, [])

  useEffect(() => {
    if (!id || id === 'test') return

    const paymentId = Number(id)
    if (!Number.isFinite(paymentId)) return

    const doJoinAndNavigate = async (entryCode: string, tid: number) => {
      if (joinedRef.current) return
      joinedRef.current = true
      try {
        await tournamentsApi.join(entryCode)
        queryClient.invalidateQueries({ queryKey: ['tournament', String(tid)] })
        queryClient.invalidateQueries({ queryKey: ['tournaments'] })
      } catch {
        // best effort — user can rejoin from tournament page
      }
      setTournamentId(tid)
    }

    const tryJoin = async (): Promise<number | null> => {
      try {
        const status = await paymentsApiClient.getPaymentStatus(paymentId)
        if (status.status === 'refunded') {
          setToBalance(true)
          queryClient.invalidateQueries({ queryKey: ['wallet'] })
          return status.tournament_id ?? null
        }
        if (status.status === 'completed') {
          const tid = status.tournament_id ?? null
          const code = tournamentCodeFromUrl

          if (tid != null) {
            const tournament = await tournamentsApi.get(tid)
            await doJoinAndNavigate(tournament.entry_code, tid)
            return tid
          }
          if (code) {
            const tournament = await tournamentsApi.byCode(code)
            await doJoinAndNavigate(tournament.entry_code, tournament.id)
            return tournament.id
          }
        }
      } catch {
        // ignore — will retry
      }
      return null
    }

    let attempts = 0
    let interval = MIN_POLL_INTERVAL_MS
    let timer: ReturnType<typeof setTimeout> | null = null
    let cancelled = false

    const poll = async () => {
      if (cancelled) return
      const tid = await tryJoin()
      if (cancelled) return
      if (tid != null) {
        setTournamentId(tid)
        return
      }
      attempts += 1
      if (attempts < MAX_POLL_ATTEMPTS) {
        interval = Math.min(MAX_POLL_INTERVAL_MS, Math.round(interval * POLL_BACKOFF_FACTOR))
        timer = setTimeout(poll, interval)
      }
    }

    timer = setTimeout(poll, INITIAL_POLL_DELAY_MS)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [id, tournamentCodeFromUrl, queryClient])

  useEffect(() => {
    if (tournamentId == null) return

    const timer = setTimeout(() => {
      navigate(`/tournaments/${tournamentId}`, { replace: true })
    }, AUTO_REDIRECT_MS)

    return () => clearTimeout(timer)
  }, [tournamentId, navigate])

  const handleReturn = () => {
    if (tournamentId != null) {
      navigate(`/tournaments/${tournamentId}`, { replace: true })
    } else if (tournamentCodeFromUrl) {
      tournamentsApi.byCode(tournamentCodeFromUrl)
        .then((t) => navigate(`/tournaments/${t.id}`, { replace: true }))
        .catch(() => navigate('/tournaments', { replace: true }))
    } else {
      navigate('/tournaments', { replace: true })
    }
  }

  return (
    <div className="flex flex-col items-center px-4 pt-12 pb-6 min-h-full">
      <div className="w-20 h-20 rounded-full bg-tg-accent/20 flex items-center justify-center mb-5">
        <CheckCircle2 className="h-10 w-10 text-tg-accent" strokeWidth={2} />
      </div>

      <h1 className="text-tg-text font-extrabold text-2xl mb-2">{toBalance ? tr('Деньги на вашем балансе') : tr('Оплата прошла!')}</h1>
      <p className="text-tg-muted text-sm mb-8 text-center max-w-[280px]">
        {toBalance
          ? tr('Этим платежом взнос оплатить уже было нельзя, поэтому сумма зачислена на баланс в приложении.')
          : tr('Платёж успешно обработан. Спасибо за оплату!')}
      </p>

      <div className="w-full bg-tg-card rounded-tg p-5 mb-6 relative overflow-hidden">
        <div className="absolute -left-3 top-1/2 -translate-y-1/2 w-6 h-6 bg-tg-bg rounded-full" />
        <div className="absolute -right-3 top-1/2 -translate-y-1/2 w-6 h-6 bg-tg-bg rounded-full" />

        <div className="text-center mb-4">
          <p className="ui-label mb-1">{tr('Статус')}</p>
          <div className="flex items-center justify-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-tg-accent" />
            <span className="text-tg-accent font-extrabold text-lg">{toBalance ? tr('На балансе') : tr('Оплачено')}</span>
          </div>
        </div>

        {intentId && (
          <>
            <div className="border-t border-dashed border-tg-border mb-4" />
            <div className="flex items-center gap-3">
              <Volleyball className="h-4 w-4 text-tg-muted" />
              <span className="text-tg-muted text-xs truncate">{intentId}</span>
            </div>
          </>
        )}
      </div>

      <button
        type="button"
        onClick={handleReturn}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3 text-center"
      >
        {tr('Вернуться в приложение')}
      </button>

      <p className="text-tg-muted text-xs text-center">
        {tr('Автоматический возврат через несколько секунд…')}
      </p>
    </div>
  )
}
