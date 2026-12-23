import { useQuery } from '@tanstack/react-query'
import { tr } from '@/i18n'
import { paymentsApiClient } from '@/lib/api/payments'
import { cn } from '@/lib/utils'
import { isPaymentLink, linkFrom } from '@/lib/paymentLink'

/** The game's own Ziina link: pasted, or picked from those used before. */
export function PaymentLinkField({ value, onChange }: { value: string; onChange: (link: string) => void }) {
  const { data: recent = [] } = useQuery({
    queryKey: ['payment-links'],
    queryFn: paymentsApiClient.recentLinks,
    staleTime: 60_000,
  })
  return (
    <div>
      <label htmlFor="payment-link" className="ui-label block mb-1.5">{tr('Ссылка на оплату')}</label>
      <input
        id="payment-link"
        type="url"
        inputMode="url"
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(linkFrom(e.target.value))}
        placeholder="https://pay.ziina.com/…"
        className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
      />
      {value && !isPaymentLink(value) ? (
        <p role="alert" className="text-red-400 text-xs mt-1">{tr('Нужна ссылка Ziina, например https://pay.ziina.com/…')}</p>
      ) : (
        <p className="ui-text-secondary text-xs mt-1">
          {value
            ? tr('Сумма в ссылке должна совпадать с ценой участия.')
            : tr('Вставьте ссылку Ziina, и у игроков появится кнопка «Оплатить».')}
        </p>
      )}
      {recent.length > 0 && (
        <div role="group" aria-label={tr('Недавние ссылки')} className="flex flex-wrap gap-2 mt-2">
          {recent.map((r) => (
            <button
              key={r.link}
              type="button"
              aria-pressed={r.link === value}
              onClick={() => onChange(r.link === value ? '' : r.link)}
              className={cn(
                'min-h-11 max-w-full truncate rounded-tg-sm border px-3 text-sm',
                r.link === value
                  ? 'border-tg-accent bg-tg-accent text-tg-btn-text'
                  : 'border-tg-border bg-tg-secondary text-tg-text',
              )}
            >
              {r.title}{r.price_aed ? `, ${r.price_aed} AED` : ''}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
