import { useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { AlertTriangle } from 'lucide-react'
import { tg } from '@/lib/telegram'

function buildMiniAppUrl(tournamentCode?: string | null): string {
  const botUsername = (import.meta.env.VITE_TG_BOT_USERNAME ?? 'PadelBooking66_bot').replace('@', '')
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

function handleReturn(miniAppUrl: string) {
  const webapp = tg()
  if (webapp?.openTelegramLink) {
    webapp.openTelegramLink(miniAppUrl)
  } else {
    window.location.href = miniAppUrl
  }
}

export function PaymentFailurePage() {
  useEffect(() => {
    try { tg()?.MainButton?.hide?.() } catch { /* MainButton only on tournament detail */ }
  }, [])
  const [params] = useSearchParams()
  const tournamentCode = params.get('tournament')
  const miniAppUrl = buildMiniAppUrl(tournamentCode)

  return (
    <div className="flex flex-col items-center px-4 pt-12 pb-6 min-h-full">
      <div className="w-20 h-20 rounded-full bg-red-500/20 flex items-center justify-center mb-5">
        <AlertTriangle className="h-10 w-10 text-red-500" strokeWidth={2} />
      </div>

      <h1 className="text-tg-text font-extrabold text-2xl mb-2">Ошибка оплаты</h1>
      <p className="text-tg-muted text-sm mb-8 text-center max-w-[280px]">
        Не удалось обработать платёж. Попробуйте снова из приложения.
      </p>

      <button
        type="button"
        onClick={() => handleReturn(miniAppUrl)}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3 text-center"
      >
        Вернуться в приложение
      </button>
    </div>
  )
}
