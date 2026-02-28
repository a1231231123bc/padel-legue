import { AlertTriangle } from 'lucide-react'

const BOT_USERNAME = import.meta.env.VITE_TG_BOT_USERNAME ?? 'PadelBooking66_bot'
const MINI_APP_URL = `https://t.me/${BOT_USERNAME}/app`

export function PaymentFailurePage() {
  const handleReturn = () => {
    window.location.href = MINI_APP_URL
  }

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
        onClick={handleReturn}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3"
      >
        Вернуться в приложение
      </button>
    </div>
  )
}
