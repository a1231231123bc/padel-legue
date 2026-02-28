import { useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { CheckCircle2, Volleyball } from 'lucide-react'

const BOT_USERNAME = import.meta.env.VITE_TG_BOT_USERNAME ?? 'PadelBooking66_bot'
const MINI_APP_URL = `https://t.me/${BOT_USERNAME}/app`
const AUTO_REDIRECT_MS = 4000

export function PaymentSuccessPage() {
  const [params] = useSearchParams()
  const intentId = params.get('intent')

  useEffect(() => {
    const timer = setTimeout(() => {
      window.location.href = MINI_APP_URL
    }, AUTO_REDIRECT_MS)
    return () => clearTimeout(timer)
  }, [])

  const handleReturn = () => {
    window.location.href = MINI_APP_URL
  }

  return (
    <div className="flex flex-col items-center px-4 pt-12 pb-6 min-h-full">
      <div className="w-20 h-20 rounded-full bg-tg-accent/20 flex items-center justify-center mb-5">
        <CheckCircle2 className="h-10 w-10 text-tg-accent" strokeWidth={2} />
      </div>

      <h1 className="text-tg-text font-extrabold text-2xl mb-2">Оплата прошла!</h1>
      <p className="text-tg-muted text-sm mb-8 text-center max-w-[280px]">
        Платёж успешно обработан. Спасибо за оплату!
      </p>

      <div className="w-full bg-tg-card rounded-tg p-5 mb-6 relative overflow-hidden">
        <div className="absolute -left-3 top-1/2 -translate-y-1/2 w-6 h-6 bg-tg-bg rounded-full" />
        <div className="absolute -right-3 top-1/2 -translate-y-1/2 w-6 h-6 bg-tg-bg rounded-full" />

        <div className="text-center mb-4">
          <p className="ui-label mb-1">Статус</p>
          <div className="flex items-center justify-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-tg-accent" />
            <span className="text-tg-accent font-extrabold text-lg">Оплачено</span>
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
        onClick={handleReturn}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3"
      >
        Вернуться в приложение
      </button>

      <p className="text-tg-muted text-xs text-center">
        Автоматический возврат через несколько секунд…
      </p>
    </div>
  )
}
