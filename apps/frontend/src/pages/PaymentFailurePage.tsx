import { useNavigate } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, MessageCircle } from 'lucide-react'

export function PaymentFailurePage() {
  const navigate = useNavigate()

  return (
    <div className="flex flex-col items-center px-4 pt-12 pb-6 min-h-full">
      <div className="w-20 h-20 rounded-full bg-red-500/20 flex items-center justify-center mb-5">
        <AlertTriangle className="h-10 w-10 text-red-500" strokeWidth={2} />
      </div>

      <h1 className="text-tg-text font-extrabold text-2xl mb-2">Ошибка оплаты</h1>
      <p className="text-tg-muted text-sm mb-8 text-center max-w-[280px]">
        Не удалось обработать платёж. Проверьте данные карты и попробуйте снова.
      </p>

      <button
        onClick={() => navigate(-1)}
        className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 mb-3"
      >
        Попробовать снова
      </button>
      <button
        onClick={() => navigate('/home')}
        className="w-full bg-tg-card text-tg-text font-bold text-sm py-3 rounded-3xl active:opacity-70 flex items-center justify-center gap-2"
      >
        <ArrowLeft className="h-4 w-4" />
        На главную
      </button>
    </div>
  )
}
