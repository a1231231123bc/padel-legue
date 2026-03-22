import axios from 'axios'

/** localStorage flag — only honored when VITE_STAGING_* env vars are set at build time */
export const ADMIN_STAGING_API_FLAG = 'padelbook_admin_staging_api'

function trimOrigin(url: string): string {
  return url.replace(/\/$/, '')
}

function getResolvedApiOrigin(): string {
  const prod = trimOrigin(import.meta.env.VITE_API_URL ?? 'http://localhost:8000')
  const staging = trimOrigin(import.meta.env.VITE_STAGING_API_URL ?? '')
  try {
    if (
      staging
      && typeof localStorage !== 'undefined'
      && localStorage.getItem(ADMIN_STAGING_API_FLAG) === '1'
    ) {
      return staging
    }
  } catch {
    /* private mode */
  }
  return prod
}

function getResolvedPaymentsOrigin(): string {
  const prod = trimOrigin(import.meta.env.VITE_PAYMENTS_URL ?? 'http://localhost:8001')
  const staging = trimOrigin(import.meta.env.VITE_STAGING_PAYMENTS_URL ?? '')
  try {
    if (
      staging
      && typeof localStorage !== 'undefined'
      && localStorage.getItem(ADMIN_STAGING_API_FLAG) === '1'
    ) {
      return staging
    }
  } catch {
    /* private mode */
  }
  return prod
}

/** Both staging URLs defined in build — admin can toggle in Profile */
export function adminStagingApiConfigured(): boolean {
  return !!(
    import.meta.env.VITE_STAGING_API_URL?.trim()
    && import.meta.env.VITE_STAGING_PAYMENTS_URL?.trim()
  )
}

export function isAdminStagingApiEnabled(): boolean {
  if (typeof localStorage === 'undefined') return false
  try {
    return localStorage.getItem(ADMIN_STAGING_API_FLAG) === '1'
  } catch {
    return false
  }
}

export function setAdminStagingApiEnabled(enabled: boolean): void {
  try {
    if (enabled) localStorage.setItem(ADMIN_STAGING_API_FLAG, '1')
    else localStorage.removeItem(ADMIN_STAGING_API_FLAG)
  } catch {
    /* ignore */
  }
}

function getInitData(): string {
  const tgInitData = window.Telegram?.WebApp?.initData
  if (tgInitData) return tgInitData

  // Local development fallback only
  if (import.meta.env.DEV) {
    const params = new URLSearchParams(window.location.search)
    const devId = params.get('dev_id') ?? '12345'
    return `dev:${devId}`
  }

  return ''
}

export const api = axios.create({
  baseURL: `${getResolvedApiOrigin()}/api/v1`,
})

api.interceptors.request.use((config) => {
  config.baseURL = `${getResolvedApiOrigin()}/api/v1`
  const initData = getInitData()
  if (initData) {
    config.headers['X-Init-Data'] = initData
  }
  return config
})

// Types
export interface Court {
  id: number
  name: string
  description: string | null
  maps_url: string | null
  court_type: 'indoor' | 'outdoor'
  surface: string
  price_per_hour: number
  currency: string
  capacity: number
  rating: number
  reviews_count: number
  amenities: string[]
  image_url: string | null
  is_active: boolean
  open_time: string
  close_time: string
  slot_duration: number
}

export interface Slot {
  time: string
  is_available: boolean
}

export interface User {
  id: number
  telegram_id: number
  username: string | null
  first_name: string
  last_name: string | null
  photo_url: string | null
  level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
  role: 'user' | 'organizer' | 'admin' | 'superadmin'
  organizer_approved: boolean
  community_chat_id: number | null
  is_active: boolean
  games_count: number
  wins_count: number
  rating: number
}

export interface BookingPlayer {
  user_id: number
  is_confirmed: boolean
  joined_at: string
}

export interface Booking {
  id: number
  code: string
  court_id: number
  organizer_id: number
  date: string
  start_time: string
  end_time: string
  duration_hours: number
  status: 'pending' | 'confirmed' | 'cancelled' | 'completed'
  total_price: number
  currency: string
  payment_method: string | null
  reminder_sent: boolean
  created_at: string
  players: BookingPlayer[]
}

export interface BookingCreate {
  court_id: number
  date: string
  start_time: string
  duration_hours?: number
  player_ids?: number[]
  payment_method?: string
}

// API calls
export const courtsApi = {
  list: (court_type?: string) =>
    api.get<Court[]>('/courts/', { params: court_type ? { court_type } : {} }).then(r => r.data),
  get: (id: number) =>
    api.get<Court>(`/courts/${id}`).then(r => r.data),
  slots: (id: number, date: string) =>
    api.get<Slot[]>(`/courts/${id}/slots`, { params: { date } }).then(r => r.data),
}

export const usersApi = {
  me: () => api.get<User>('/users/me').then(r => r.data),
  updateMe: (data: Partial<Pick<User, 'first_name' | 'last_name' | 'username' | 'photo_url' | 'level' | 'community_chat_id'>>) =>
    api.patch<User>('/users/me', data).then(r => r.data),
  deleteMe: () => api.delete('/users/me'),
}

export const bookingsApi = {
  list: (status?: string) =>
    api.get<Booking[]>('/bookings/', { params: status ? { status } : {} }).then(r => r.data),
  get: (id: number) =>
    api.get<Booking>(`/bookings/${id}`).then(r => r.data),
  create: (data: BookingCreate) =>
    api.post<Booking>('/bookings/', data).then(r => r.data),
  cancel: (id: number) =>
    api.post<Booking>(`/bookings/${id}/cancel`).then(r => r.data),
}

// Tournament types
export type TournamentFormat =
  | 'round_robin'
  | 'single_elimination'
  | 'americano'
  | 'mexicano'
  | 'king_of_court'
  | 'doubles_matches'
  | 'social_games'
export type TournamentStatus = 'draft' | 'registration' | 'active' | 'completed' | 'cancelled'
export type MatchStatus = 'scheduled' | 'pending_confirmation' | 'completed'

export interface UserSnippet {
  id: number
  first_name: string
  last_name: string | null
  username: string | null
  photo_url: string | null
  level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
  rating: number
}

export interface TournamentParticipant {
  id: number
  user: UserSnippet
  partner: UserSnippet | null
  seed: number | null
  status: 'confirmed' | 'waitlisted' | 'invited'
  paid?: boolean  // true/false when tournament has price; undefined when free
}

export interface TournamentMatch {
  id: number
  round: number
  match_number: number
  court_number: number | null
  scheduled_time: string | null
  court_id: number | null
  team1_player1: UserSnippet | null
  team1_player2: UserSnippet | null
  team2_player1: UserSnippet | null
  team2_player2: UserSnippet | null
  status: MatchStatus
  score_team1: string | null
  score_team2: string | null
  winner_team: number | null
}

export interface LeaderboardEntry {
  rank: number
  user: UserSnippet
  partner: UserSnippet | null
  wins: number
  losses: number
  points: number
  sets_won: number
  sets_lost: number
  set_diff: number
}

export interface Tournament {
  id: number
  title: string
  description: string | null
  format: TournamentFormat
  status: TournamentStatus
  date: string
  start_time: string
  venue_name: string
  courts_count: number
  court_numbers?: number[] | null
  min_level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
  max_level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
  format_settings: Record<string, number | string | boolean>
  max_participants: number
  entry_code: string
  organizer: UserSnippet
  participant_count: number
  waitlist_count: number
  created_at: string
  participants?: TournamentParticipant[]
  matches?: TournamentMatch[]
  leaderboard?: LeaderboardEntry[]
}

export interface AppNotification {
  id: number
  type: string
  title: string
  body: string | null
  link_url: string | null
  is_read: boolean
  created_at: string
}

export interface TournamentCreate {
  title: string
  description?: string
  format: TournamentFormat
  date: string
  start_time: string
  venue_name: string
  courts_count: number
  min_level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
  max_level: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
  format_settings?: Record<string, number | string | boolean>
}

export interface ReplaceParticipantPayload {
  new_user_id?: number
  new_username?: string
}

export interface AddManualParticipantPayload {
  username?: string
  name?: string
  level?: 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
}

export interface AdminGrantAccessPayload {
  telegram_id: number
  role: 'user' | 'organizer' | 'admin' | 'superadmin'
  organizer_approved?: boolean
}

export interface AdminCourtCreatePayload {
  name: string
  maps_url: string
}

export const tournamentsApi = {
  list: (all = false) =>
    api.get<Tournament[]>('/tournaments/', { params: all ? { all: true } : {} }).then(r => r.data),
  get: (id: number) =>
    api.get<Tournament>(`/tournaments/${id}`).then(r => r.data),
  byCode: (entryCode: string) =>
    api.get<Tournament>(`/tournaments/by-code/${entryCode}`).then(r => r.data),
  create: (data: TournamentCreate) =>
    api.post<Tournament>('/tournaments/', data).then(r => r.data),
  update: (id: number, data: TournamentCreate) =>
    api.patch<Tournament>(`/tournaments/${id}`, data).then(r => r.data),
  open: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/open`).then(r => r.data),
  join: (entryCode: string) =>
    api.post<Tournament>(`/tournaments/join/${entryCode}`).then(r => r.data),
  leave: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/leave`).then(r => r.data),
  start: (id: number, payload?: { court_numbers?: number[] }) =>
    api.post<Tournament>(`/tournaments/${id}/start`, payload ?? {}).then(r => r.data),
  cancel: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/cancel`).then(r => r.data),
  delete: (id: number) =>
    api.delete(`/tournaments/${id}`).then(() => undefined),
  kickParticipant: (tournamentId: number, userId: number) =>
    api.post<Tournament>(`/tournaments/${tournamentId}/participants/${userId}/kick`).then(r => r.data),
  replaceParticipant: (tournamentId: number, userId: number, payload: ReplaceParticipantPayload) =>
    api.post<Tournament>(`/tournaments/${tournamentId}/participants/${userId}/replace`, payload).then(r => r.data),
  addManualParticipant: (tournamentId: number, payload: AddManualParticipantPayload) =>
    api.post<Tournament>(`/tournaments/${tournamentId}/participants/manual`, payload).then(r => r.data),
  complete: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/complete`).then(r => r.data),
  closeRegistration: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/close-registration`).then(r => r.data),
  confirmWaitlist: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/waitlist/confirm`).then(r => r.data),
  declineWaitlist: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/waitlist/decline`).then(r => r.data),
  submitScore: (tournamentId: number, matchId: number, data: { score_team1: string; score_team2: string; winner_team: number }) =>
    api.post<TournamentMatch>(`/tournaments/${tournamentId}/matches/${matchId}/score`, data).then(r => r.data),
}

export const notificationsApi = {
  list: (limit = 100) =>
    api.get<AppNotification[]>('/notifications/', { params: { limit } }).then(r => r.data),
  unreadCount: () =>
    api.get<{ count: number }>('/notifications/unread-count').then(r => r.data),
  markRead: (id: number) =>
    api.post<AppNotification>(`/notifications/${id}/read`).then(r => r.data),
  markAllRead: () =>
    api.post<{ updated: number }>('/notifications/read-all').then(r => r.data),
}

export interface AdminCourtUpdatePayload {
  name?: string
  maps_url?: string
  is_active?: boolean
}

export const adminApi = {
  grantAccess: (payload: AdminGrantAccessPayload) =>
    api.post<User>('/admin/users/grant', payload).then(r => r.data),
  listCourts: () =>
    api.get<Court[]>('/admin/courts').then(r => r.data),
  createCourt: (payload: AdminCourtCreatePayload) =>
    api.post<Court>('/admin/courts', payload).then(r => r.data),
  updateCourt: (id: number, payload: AdminCourtUpdatePayload) =>
    api.patch<Court>(`/admin/courts/${id}`, payload).then(r => r.data),
  deleteCourt: (id: number) =>
    api.delete(`/admin/courts/${id}`).then(() => undefined),
  dashboard: () =>
    api.get<AdminDashboardData>('/admin/dashboard').then(r => r.data),
  tournamentDashboard: (id: number) =>
    api.get<AdminTournamentDashboard>(`/admin/tournaments/${id}/dashboard`).then(r => r.data),
  userDashboard: (id: number) =>
    api.get<AdminUserDashboard>(`/admin/users/${id}/dashboard`).then(r => r.data),
  payments: (params?: { status?: string; type?: string; page?: number; per_page?: number }) =>
    api.get<AdminPaymentsListResponse>('/admin/payments', { params }).then(r => r.data),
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
      id: number; name: string; level: string; games: number; wins: number; rating: number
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
      id: number; title: string; status: string; date: string; format: string; max_participants: number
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
      id: number; tournament_id: number | null; user_id: number | null
      amount: number; currency: string; status: string; created_at: string | null
    }>
  }
}

export interface AdminTournamentDashboard {
  tournament: {
    id: number; title: string; description: string | null
    organizer_id: number; organizer_name: string
    format: string; status: string
    date: string; start_time: string
    venue_name: string; courts_count: number
    min_level: string; max_level: string
    format_settings: Record<string, unknown>
    max_participants: number; entry_code: string
    created_at: string | null
  }
  participants: Array<{
    participant_id: number; user_id: number
    partner_id: number | null; seed: number | null
    status: string; waitlisted_at: string | null
    name: string; username: string | null
    level: string; telegram_id: number
    games_count: number; wins_count: number
    payment: {
      payment_id: number; amount: number; currency: string
      status: string; intent_id: string
      paid_at: string | null; created_at: string | null
    } | null
    wallet_transactions: Array<{
      type: string; amount: number; balance_after: number; created_at: string | null
    }>
    pay_method: 'none' | 'card' | 'wallet' | 'wallet+card'
  }>
  summary: {
    total_participants: number; confirmed: number; waitlisted: number
    paid_card: number; paid_wallet: number; unpaid: number
    total_revenue: number; fill_rate: number
  }
}

export interface AdminPaymentItem {
  id: number; tournament_id: number | null; booking_id: number | null; user_id: number | null
  amount: number; wallet_amount: number; currency: string; status: string
  intent_id: string; fee_amount: number | null
  paid_at: string | null; refunded_at: string | null; created_at: string | null
  error_message: string | null; method: string
  user_name: string | null; user_username: string | null; user_telegram_id: number | null
  tournament_title: string | null
}

export interface AdminPaymentsListResponse {
  payments: AdminPaymentItem[]
  summary: {
    total_count: number; gmv: number; refunded_sum: number
    completed_count: number; refunded_count: number; failed_count: number; cancelled_count: number
  }
  page: number; per_page: number; total_pages: number
}

export interface AdminUserDashboard {
  user: {
    id: number; telegram_id: number; username: string | null
    first_name: string; last_name: string | null; photo_url: string | null
    name: string; level: string; role: string
    organizer_approved: boolean; is_active: boolean
    games_count: number; wins_count: number; rating: number; winrate: number
    created_at: string | null; updated_at: string | null
  }
  tournaments: Array<{
    id: number; title: string; status: string; date: string; format: string; participant_status: string
  }>
  organized: Array<{
    id: number; title: string; status: string; date: string; format: string; max_participants: number
  }>
  bookings: Array<{
    id: number; code: string; status: string; date: string; start_time: string; total_price: number; currency: string
  }>
  payments: Array<{
    id: number; tournament_id: number | null; booking_id: number | null
    amount: number; currency: string; status: string; intent_id: string
    paid_at: string | null; created_at: string | null
  }>
  wallet: { balance: number; currency: string; updated_at: string | null } | null
  wallet_transactions: Array<{
    type: string; amount: number; reference_type: string | null; reference_id: number | null
    description: string | null; balance_after: number; created_at: string | null
  }>
  summary: {
    tournaments_played: number; tournaments_organized: number
    bookings_count: number; payments_count: number
    total_spent: number; total_refunded: number; wallet_balance: number
  }
}

// Payments service (base URL follows admin staging toggle)
export const paymentsApi = axios.create({
  baseURL: `${getResolvedPaymentsOrigin()}/api/v1`,
})

paymentsApi.interceptors.request.use((config) => {
  config.baseURL = `${getResolvedPaymentsOrigin()}/api/v1`
  const initData = getInitData()
  if (initData) {
    config.headers['X-Init-Data'] = initData
  }
  return config
})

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
  status: 'created' | 'requires_payment' | 'requires_action' | 'pending' | 'completed' | 'failed' | 'cancelled' | 'refunded'
  amount: number
  currency: string
  paid_at: string | null
  error_message: string | null
  created_at: string
}

export const paymentsApiClient = {
  createPayment: (bookingId: number) =>
    paymentsApi.post<PaymentCreateResponse>('/payments/create', { booking_id: bookingId }).then(r => r.data),
  tournamentCheckout: (params: { tournament_id: number; amount: number; currency?: string; tournament_code?: string }) =>
    paymentsApi.post<TournamentCheckoutResponse>('/payments/tournament-checkout', params).then(r => r.data),
  tournamentRefund: (tournamentId: number) =>
    paymentsApi.post<TournamentRefundResponse>('/payments/tournament-refund', { tournament_id: tournamentId }).then(r => r.data),
  getPaymentStatus: (paymentId: number) =>
    paymentsApi.get<PaymentStatusResponse>(`/payments/${paymentId}/status`).then(r => r.data),
  testCheckout: (tournamentCode?: string) =>
    paymentsApi.post<{ status: string; intent_id: string; redirect_url: string }>(
      '/payments/test-checkout',
      { tournament_code: tournamentCode ?? '' },
    ).then(r => r.data),
  getWallet: () =>
    paymentsApi.get<WalletInfo>('/wallet').then(r => r.data),
}
