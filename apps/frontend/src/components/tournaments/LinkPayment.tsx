import type { MouseEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Banknote, CreditCard, Receipt } from 'lucide-react'
import { paymentsApiClient } from '@/lib/api/payments'
import { openLink, TELEGRAM_BOT_USERNAME } from '@/lib/telegram'
import { tr } from '@/i18n'

const BOT_RECEIPT_URL = `https://t.me/${TELEGRAM_BOT_USERNAME}?start=receipt`

/** For a player who has not paid: pay by the club's link, then send the bot a receipt. */
export function LinkPayment({ tournamentId, price, discounted, link, inReview, paysCash }: {
  tournamentId: number
  price: number
  /** The price is this player's own: the payment page still shows the usual one. */
  discounted?: boolean
  link: string
  inReview: boolean
  paysCash: boolean
}) {
  const queryClient = useQueryClient()
  const { mutate: tell, isPending } = useMutation({
    mutationFn: (how: 'paid' | 'cash') =>
      how === 'paid' ? paymentsApiClient.paidByLink(tournamentId) : paymentsApiClient.payInCash(tournamentId),
    onSuccess: ({ text }) => window.alert(text),
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
      window.alert(typeof detail === 'string' ? detail : tr('Не удалось сохранить. Попробуйте ещё раз.'))
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['tournament'] }),
  })
  const external = (url: string) => ({
    href: url,
    target: '_blank',
    rel: 'noopener noreferrer',
    onClick: (e: MouseEvent) => openLink(e, url),
  })

  return (
    <section className="bg-tg-card border border-tg-border rounded-tg p-4" aria-label={tr('Оплата участия')}>
      <div className="flex justify-between items-baseline gap-3 mb-1">
        <h3 className="text-tg-text font-bold text-base">{tr('Оплата участия')}</h3>
        <span className="text-tg-text font-extrabold text-lg whitespace-nowrap">{price} AED</span>
      </div>
      <p className="text-tg-muted text-sm mb-4">
        {inReview
          ? tr('Организатор проверяет вашу оплату. Ответ придёт в бота.')
          : paysCash
            ? tr('Вы выбрали наличные на месте. Передумаете, оплатите по ссылке.')
            : tr('Оплатите по ссылке и пришлите боту скриншот чека или заплатите наличными на месте.')}
      </p>
      {discounted && !inReview && (
        <p className="text-tg-text text-sm -mt-2 mb-4">
          {tr('У вас скидка. Если на странице оплаты стоит другая сумма, заплатите {price} AED наличными на месте.', { price: String(price) })}
        </p>
      )}
      <div className="flex flex-col gap-2">
        {!inReview && (
          <a
            {...external(link)}
            className="min-h-11 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg flex items-center justify-center gap-2 active:opacity-70"
          >
            <CreditCard className="h-5 w-5" />
            {tr('Оплатить по ссылке')}
          </a>
        )}
        {!inReview && !paysCash && (
          <button
            type="button"
            onClick={() => tell('cash')}
            disabled={isPending}
            className="min-h-11 border border-tg-accent text-tg-accent font-bold text-sm py-3 rounded-tg flex items-center justify-center gap-2 active:opacity-70 disabled:opacity-50"
          >
            <Banknote className="h-5 w-5" />
            {tr('Наличными на месте')}
          </button>
        )}
        <a
          {...external(BOT_RECEIPT_URL)}
          className="min-h-11 border border-tg-accent text-tg-accent font-bold text-sm py-3 rounded-tg flex items-center justify-center gap-2 active:opacity-70"
        >
          <Receipt className="h-5 w-5" />
          {tr('Отправить чек боту')}
        </a>
        {!inReview && (
          <button
            type="button"
            onClick={() => tell('paid')}
            disabled={isPending}
            className="min-h-11 text-tg-text font-semibold text-sm py-3 active:opacity-70 disabled:opacity-50"
          >
            {tr('Я оплатил(а), чека нет')}
          </button>
        )}
      </div>
    </section>
  )
}
