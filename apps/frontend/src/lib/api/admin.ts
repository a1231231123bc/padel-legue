import { api } from '@/lib/apiClient'
import type { Court } from '@/lib/api/courts'
import type { User } from '@/lib/api/users'

export interface AdminGrantAccessPayload {
  telegram_id: number
  role: 'user' | 'organizer' | 'admin' | 'superadmin'
  organizer_approved?: boolean
}

export interface AdminCourtCreatePayload {
  name: string
  maps_url: string
}

export interface AdminCourtUpdatePayload {
  name?: string
  maps_url?: string
  is_active?: boolean
}

export interface AdminDashboardData {
  users: {
    total: number
    new_week: number
    new_month: number
    levels: Record<string, number>
    roles: Record<string, number>
    growth: Array<{ date: string; count: number }>
    top_players: Array<{
      id: number
      name: string
      level: string
      games: number
      wins: number
      rating: number
    }>
  }
  tournaments: {
    total: number
    by_status: Record<string, number>
    by_format: Record<string, number>
    total_participants: number
    avg_participants: number
    total_matches: number
    matches_by_status: Record<string, number>
    growth: Array<{ date: string; count: number }>
    recent: Array<{
      id: number
      title: string
      status: string
      date: string
      format: string
      max_participants: number
    }>
  }
  bookings: {
    total: number
    by_status: Record<string, number>
    revenue: number
  }
  courts: {
    total: number
    active: number
  }
  notifications: {
    total: number
    unread: number
  }
  payments: {
    total: number
    by_status: Record<string, number>
    gmv: number
    avg_amount: number
    refunds_count: number
    refunds_sum: number
    total_fees: number
    wallets_total: number
    wallets_balance_sum: number
    wallets_nonzero: number
    recent: Array<{
      id: number
      tournament_id: number | null
      user_id: number | null
      amount: number
      currency: string
      status: string
      created_at: string | null
    }>
  }
}

export interface AdminTournamentDashboard {
  tournament: {
    id: number
    title: string
    description: string | null
    organizer_id: number
    organizer_name: string
    format: string
    status: string
    date: string
    start_time: string
    venue_name: string
    courts_count: number
    min_level: string
    max_level: string
    format_settings: Record<string, unknown>
    max_participants: number
    entry_code: string
    created_at: string | null
  }
  participants: Array<{
    participant_id: number
    user_id: number
    partner_id: number | null
    seed: number | null
    status: string
    waitlisted_at: string | null
    name: string
    username: string | null
    level: string
    telegram_id: number
    games_count: number
    wins_count: number
    payment: {
      payment_id: number
      amount: number
      currency: string
      status: string
      intent_id: string
      paid_at: string | null
      created_at: string | null
    } | null
    wallet_transactions: Array<{
      type: string
      amount: number
      balance_after: number
      created_at: string | null
    }>
    pay_method: 'none' | 'card' | 'wallet' | 'wallet+card'
  }>
  summary: {
    total_participants: number
    confirmed: number
    waitlisted: number
    paid_card: number
    paid_wallet: number
    unpaid: number
    total_revenue: number
    fill_rate: number
  }
}

export interface AdminPaymentItem {
  id: number
  tournament_id: number | null
  booking_id: number | null
  user_id: number | null
  amount: number
  wallet_amount: number
  currency: string
  status: string
  intent_id: string
  fee_amount: number | null
  paid_at: string | null
  refunded_at: string | null
  created_at: string | null
  error_message: string | null
  method: string
  user_name: string | null
  user_username: string | null
  user_telegram_id: number | null
  tournament_title: string | null
}

export interface AdminPaymentsListResponse {
  payments: AdminPaymentItem[]
  summary: {
    total_count: number
    gmv: number
    refunded_sum: number
    completed_count: number
    refunded_count: number
    failed_count: number
    cancelled_count: number
  }
  page: number
  per_page: number
  total_pages: number
}

export interface AdminUserDashboard {
  user: {
    id: number
    telegram_id: number
    username: string | null
    first_name: string
    last_name: string | null
    photo_url: string | null
    name: string
    level: string
    role: string
    organizer_approved: boolean
    is_active: boolean
    games_count: number
    wins_count: number
    rating: number
    winrate: number
    created_at: string | null
    updated_at: string | null
    gender?: 'female' | 'male' | null
  }
  tournaments: Array<{
    id: number
    title: string
    status: string
    date: string
    format: string
    participant_status: string
  }>
  organized: Array<{
    id: number
    title: string
    status: string
    date: string
    format: string
    max_participants: number
  }>
  bookings: Array<{
    id: number
    code: string
    status: string
    date: string
    start_time: string
    total_price: number
    currency: string
  }>
  payments: Array<{
    id: number
    tournament_id: number | null
    booking_id: number | null
    amount: number
    currency: string
    status: string
    intent_id: string
    paid_at: string | null
    created_at: string | null
  }>
  wallet: { balance: number; currency: string; updated_at: string | null } | null
  wallet_transactions: Array<{
    type: string
    amount: number
    reference_type: string | null
    reference_id: number | null
    description: string | null
    balance_after: number
    created_at: string | null
  }>
  summary: {
    tournaments_played: number
    tournaments_organized: number
    bookings_count: number
    payments_count: number
    total_spent: number
    total_refunded: number
    wallet_balance: number
  }
}

export const adminApi = {
  grantAccess: (payload: AdminGrantAccessPayload) =>
    api.post<User>('/admin/users/grant', payload).then((r) => r.data),
  listCourts: () => api.get<Court[]>('/admin/courts').then((r) => r.data),
  createCourt: (payload: AdminCourtCreatePayload) =>
    api.post<Court>('/admin/courts', payload).then((r) => r.data),
  updateCourt: (id: number, payload: AdminCourtUpdatePayload) =>
    api.patch<Court>(`/admin/courts/${id}`, payload).then((r) => r.data),
  deleteCourt: (id: number) => api.delete(`/admin/courts/${id}`).then(() => undefined),
  dashboard: () => api.get<AdminDashboardData>('/admin/dashboard').then((r) => r.data),
  tournamentDashboard: (id: number) =>
    api.get<AdminTournamentDashboard>(`/admin/tournaments/${id}/dashboard`).then((r) => r.data),
  setUserGender: (id: number, gender: 'female' | 'male' | null) =>
    api.patch<User>(`/admin/users/${id}/gender`, { gender }).then((r) => r.data),
  setUserRating: (id: number, rating: number) =>
    api.patch<User>(`/admin/users/${id}/rating`, { rating }).then((r) => r.data),
  userDashboard: (id: number) =>
    api.get<AdminUserDashboard>(`/admin/users/${id}/dashboard`).then((r) => r.data),
  payments: (params?: { status?: string; type?: string; page?: number; per_page?: number }) =>
    api.get<AdminPaymentsListResponse>('/admin/payments', { params }).then((r) => r.data),
}
