import { useEffect } from 'react'
import { useSearchParams, useNavigate } from 'react-router-dom'
import { XCircle } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { tg, TELEGRAM_BOT_USERNAME } from '@/lib/telegram'
import { tr } from '@/i18n'

function buildMiniAppUrl(tournamentCode?: string | null): string {
  const botUsername = TELEGRAM_BOT_USERNAME
  const appShortName = (import.meta.env.VITE_TELEGRAM_APP_SHORT_NAME ?? '').trim()

  if (tournamentCode) {
    const startParam = encodeURIComponent(`tournament_${tournamentCode}`)
    return appShortName
      ? `https://t.me/${botUsername}/${appShortName}?startapp=${startParam}`
      : `https://t.me/${botUsername}?startapp=${startParam}`
  }

  return appShortName
    ? `https://t.me/${botUsername}/${appShortName}`
    : `https://t.me/${botUsername}`
}

export function PaymentCancelPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const tournamentId = params.get('tournament_id')
  const tournamentCode = params.get('tournament')
  const canNavigateToTournament = tournamentId && /^\d+$/.test(tournamentId)
  const miniAppUrl = buildMiniAppUrl(tournamentCode)

  useEffect(() => {
    try { tg()?.MainButton?.hide?.() } catch { /* MainButton only on tournament detail */ }
  }, [])

  const handleReturn = () => {
    if (canNavigateToTournament) {
      navigate(`/tournaments/${tournamentId}`, { replace: true })
    } else {
      const webapp = tg()
      if (webapp?.openTelegramLink) {
        webapp.openTelegramLink(miniAppUrl)
      } else {
        window.location.href = miniAppUrl
      }
    }
  }

  return (
    <>
      {canNavigateToTournament && (
        <PageHeader title={tr('Оплата отменена')} backTo={`/tournaments/${tournamentId}`} />
      )}
      <div className="flex flex-col items-center px-4 pt-12 pb-6 min-h-full">
      <div className="w-20 h-20 rounded-full bg-orange-500/20 flex items-center justify-center mb-5">
        <XCircle className="h-10 w-10 text-orange-500" strokeWidth={2} />
      </div>

      <h1 className="text-tg-text font-extrabold text-2xl mb-2">{tr('Оплата отменена')}</h1>
      <p className="text-tg-muted text-sm mb-8 text-center max-w-[280px]">
        {tr('Вы отменили оплату. Можете попробовать снова из приложения.')}
      </p>

      <button
        type="button"
        onClick={handleReturn}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3 text-center"
      >
        {tr('Вернуться в приложение')}
      </button>
    </div>
    </>
  )
}
