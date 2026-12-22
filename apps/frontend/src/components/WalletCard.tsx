import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronDown, Wallet } from 'lucide-react'
import { paymentsApiClient } from '@/lib/api'
import { cn } from '@/lib/utils'
import { locale, tr } from '@/i18n'

const MOVE_TEXT: Record<string, string> = {
  manual_credit: 'Пополнение наличными',
  manual_debit: 'Возврат наличными',
  tournament_debit: 'Взнос за турнир',
  tournament_refund_credit: 'Возврат взноса',
  booking_debit: 'Бронь корта',
  cancellation_credit: 'Возврат за бронь',
}

/** The player's balance in the profile; a tap shows where the money went. */
export function WalletCard() {
  const [open, setOpen] = useState(false)
  const { data } = useQuery({
    queryKey: ['wallet', 'transactions'],
    queryFn: paymentsApiClient.getWalletTransactions,
    staleTime: 30_000,
  })
  if (!data?.transactions.length) return null
  const sum = (fils: number) => (fils / 100).toLocaleString(locale(), { maximumFractionDigits: 2 })
  return (
    <div className="mx-4 mb-4 bg-tg-card border border-tg-border rounded-tg">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="w-full p-4 flex items-center gap-3 text-left active:opacity-70"
      >
        <span className="w-10 h-10 rounded-full bg-tg-accent/15 flex items-center justify-center">
          <Wallet className="h-5 w-5 text-tg-accent" strokeWidth={2} />
        </span>
        <span className="flex-1 min-w-0">
          <span className="block text-tg-muted text-xs font-semibold">{tr('Баланс')}</span>
          <span className="block text-tg-text font-extrabold text-lg leading-tight">{sum(data.balance)} {data.currency}</span>
        </span>
        <ChevronDown className={cn('h-5 w-5 text-tg-muted transition-transform', open && 'rotate-180')} strokeWidth={2} />
      </button>
      {open && (
        <ul className="px-4 pb-2">
          {data.transactions.map((t) => (
            <li key={t.id} className="flex items-center gap-3 py-2.5 border-t border-tg-border">
              <span className="flex-1 min-w-0">
                <span className="block text-tg-text text-sm font-semibold">{tr(MOVE_TEXT[t.type] ?? 'Операция')}</span>
                <span className="block text-tg-muted text-xs">
                  {new Date(t.created_at).toLocaleDateString(locale(), { day: 'numeric', month: 'long' })}
                </span>
              </span>
              <span className={cn('text-sm font-bold', t.amount > 0 ? 'text-tg-accent' : 'text-tg-text')}>
                {t.amount > 0 ? '+' : '−'}{sum(Math.abs(t.amount))}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
