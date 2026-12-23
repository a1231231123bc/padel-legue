import type { RecentLink } from '@/lib/paymentLink'
import { paymentsApi } from '@/lib/apiClient'

export interface PaymentCreateResponse {
  payment_id: number
  ziina_intent_id: string
  redirect_url: string
  amount: number
  currency: string
}

export interface WalletInfo {
  user_id: number
  balance: number
  balance_display: string
  currency: string
}

export interface WalletTransactions {
  balance: number
  currency: string
  transactions: { id: number; amount: number; type: string; created_at: string }[]
}

export interface FreeGames {
  /** Unused free games by term; valid_until is the last day of a game, null = no term. */
  grants: { left: number; valid_until: string | null }[]
  /** Ids of games already covered by a free one. */
  used_for: number[]
}

export interface TournamentCheckoutResponse {
  status: string
  payment_id: number
  redirect_url: string
}

export interface TournamentRefundResponse {
  status: string
  credited: number
  currency?: string
}

export interface PaymentStatusResponse {
  payment_id: number
  booking_id: number | null
  tournament_id: number | null
  ziina_intent_id: string
  status:
    | 'created'
    | 'requires_payment'
    | 'requires_action'
    | 'pending'
    | 'completed'
    | 'failed'
    | 'cancelled'
    | 'refunded'
  amount: number
  currency: string
  paid_at: string | null
  error_message: string | null
  created_at: string
}

/** A Ziina account of the club; the admin picks one for each game. */
export interface ZiinaAccount {
  no: number
  title: string
}

export const paymentsApiClient = {
  /** «Я оплатил(а)» after paying by the club's link: an admin is asked to confirm. */
  paidByLink: (tournamentId: number) =>
    paymentsApi.post<{ text: string }>('/payments/paid-by-link', { tournament_id: tournamentId }).then((r) => r.data),
  /** «Наличными на месте» in a game with a payment link: the admins see it, the fee stays due. */
  payInCash: (tournamentId: number) =>
    paymentsApi.post<{ text: string }>('/payments/pay-in-cash', { tournament_id: tournamentId }).then((r) => r.data),
  recentLinks: () => paymentsApi.get<RecentLink[]>('/payments/links').then((r) => r.data),
  ziinaAccounts: () => paymentsApi.get<ZiinaAccount[]>('/payments/accounts').then((r) => r.data),
  createPayment: (bookingId: number) =>
    paymentsApi
      .post<PaymentCreateResponse>('/payments/create', { booking_id: bookingId })
      .then((r) => r.data),
  tournamentCheckout: (params: {
    tournament_id: number
    amount: number
    tournament_code?: string
  }) =>
    paymentsApi
      .post<TournamentCheckoutResponse>('/payments/tournament-checkout', params)
      .then((r) => r.data),
  tournamentRefund: (tournamentId: number) =>
    paymentsApi
      .post<TournamentRefundResponse>('/payments/tournament-refund', {
        tournament_id: tournamentId,
      })
      .then((r) => r.data),
  getPaymentStatus: (paymentId: number) =>
    paymentsApi.get<PaymentStatusResponse>(`/payments/${paymentId}/status`).then((r) => r.data),
  testCheckout: (tournamentCode?: string) =>
    paymentsApi
      .post<{ status: string; intent_id: string; redirect_url: string }>(
        '/payments/test-checkout',
        { tournament_code: tournamentCode ?? '' },
      )
      .then((r) => r.data),
  getWalletTransactions: () =>
    paymentsApi.get<WalletTransactions>('/wallet/transactions').then((r) => r.data),
  freeGames: () => paymentsApi.get<FreeGames>('/payments/free-games').then((r) => r.data),
  spendFreeGame: (tournamentId: number) =>
    paymentsApi.post('/payments/free-game', { tournament_id: tournamentId }),
  getWallet: () => paymentsApi.get<WalletInfo>('/wallet').then((r) => r.data),
}
