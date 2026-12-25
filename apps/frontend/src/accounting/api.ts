import type { RecentLink } from '@/lib/paymentLink'
import { isAxiosError } from 'axios'
import { api } from '@/lib/apiClient'

/** All amounts are in fils (1 AED = 100). */
export type Kind = 'fee' | 'income' | 'expense' | 'deposit' | 'payout'
export type Category = 'courts' | 'balls' | 'prizes' | 'photo' | 'food' | 'other'

export interface Entry {
  id: number
  kind: Kind
  tournament_id: number | null
  category: Category
  title: string
  amount: number
  player_id: number | null
  is_paid: boolean
  /** A fee taken from the player's balance, not handed over in cash. */
  from_balance: boolean
  /** Covered by a free game an admin gave to the player: the amount is 0. */
  free_game: boolean
  /** Paid by card: the name of the Ziina account that got the money. */
  ziina: string | null
  /** Paid at the reception, not to the organizers. */
  at_reception: boolean
  /** The admin who took the cash. */
  cash_holder_id: number | null
  occurred_on: string
  due_on: string | null
  has_receipt: boolean
}

export interface ZiinaTotal {
  no: number
  title: string
  total: number
}

export interface TournamentRow {
  id: number
  title: string
  date: string
  format: string
  status: 'draft' | 'registration' | 'active' | 'completed' | 'cancelled'
  price: number
  players: number
  max_players: number
  courts_count: number
  /** The tournament has begun, so unpaid fees are debts. */
  started: boolean
  closed_at: string | null
  income: number
  fees_received: number
  debt: number
  debtors: number
  other_income: number
  income_pending: number
  expenses: number
  unpaid: number
  profit: number
  cash: number
  by_category: Partial<Record<Category, number>>
}

export interface Plan {
  price: number
  players: number
  courts: number
  hours: number
  court_rate: number
  balls: number
  prizes: number
  photo: number
  food: number
  other: number
  sponsor: number
}

export interface TournamentDetail extends TournamentRow {
  plan: Plan | null
  previous_plan: Plan | null
  reminded_at: string | null
  /** Opens the game in the Mini App, for sharing with players. */
  link: string
  roster: { id: number; name: string; balance: number; free_games: number; fees: Entry[]; due: number;
    /** What this player pays: less than the game's price with a discount. */
    price: number; left?: boolean; pays_cash?: boolean }[]
  entries: Entry[]
  /** Ziina accounts a fee can come to, the game's own first. */
  pay_accounts: { no: number; title: string }[]
  /** Who may take a fee in cash. Empty: a club where it is not written down. */
  cash_holders: { id: number; name: string }[]
  /** Names of those who took cash for this game. */
  holder_names: Record<number, string>
  settled: boolean
}

export interface Overview {
  income: number
  fees: number
  other_income: number
  expenses: number
  profit: number
  debt: number
  general_expenses: number
  by_category: Partial<Record<Category, number>>
  cash: number
  tournaments: TournamentRow[]
  to_pay: Entry[]
}

export interface Move extends Entry {
  tournament: string | null
  author?: string | null
  /** Who took the cash from the player. */
  holder?: string | null
  balance: number
}

export interface PlayerBalance {
  id: number
  name: string
  username: string | null
  balance: number
  /** Unused free games that have not expired. */
  free_games: number
  /** Added by hand and has never opened the app. */
  manual: boolean
}

/** A correction of something already written down. */
export interface Change {
  id: number
  action: 'edit' | 'pay' | 'delete' | 'merge'
  before: Partial<Entry> & { title: string }
  after: (Partial<Entry> & { title: string }) | null
  tournament_before: string | null
  tournament_after: string | null
  author: string | null
  created_at: string
}

export type JournalArea = 'all' | 'money' | 'signups' | 'games' | 'bot' | 'refusals'

export interface JournalFilters {
  area: JournalArea
  tournament_id?: number
  user_id?: number
  date_from?: string
  date_to?: string
}

export interface JournalRow {
  id: number
  at: string
  title: string
  details: string
  who: string
  /** Where it was done: the app, the bot, the accounting… */
  source: string
  /** Whom it concerns, when that is not who did it. */
  player: string | null
  tournament: string | null
  refused: boolean
}

export interface FreeGameGrant {
  id: number
  games: number
  used: number
  left: number
  /** The last day of a game they cover. */
  valid_until: string | null
  expired: boolean
  revoked: boolean
  author: string | null
  created_at: string
}

export interface BalanceMove {
  id: number
  amount: number
  type: string
  tournament: string | null
  balance_after: number
  created_at: string
}

export interface Cash {
  total: number
  /** Card payments, apart from the cash box. Empty while no account is set up. */
  ziina: ZiinaTotal[]
  /** Paid at the reception, apart from the cash box too. */
  reception: number
  /** What each admin took from the players in cash; id null: not written down who. */
  taken_by: { id: number | null; name: string | null; total: number }[]
  /** Part of the box that still belongs to the players. */
  on_balances: number
  to_receive: number
  to_pay: number
  pending: (Entry & { tournament: string | null })[]
  moves: Move[]
}

export interface EntryInput {
  kind: 'income' | 'expense'
  tournament_id: number | null
  category: Category
  title: string
  amount: number
  is_paid: boolean
  occurred_on: string
  due_on: string | null
  has_receipt: boolean
}

export type Level = 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
export type GameFormat = 'americano' | 'mexicano' | 'king_of_court' | 'round_robin'

export interface GameSettings {
  format: string
  start_time: string
  venue_name: string
  courts_count: number
  min_level: Level
  max_level: Level
  price_aed: number
  mixed_pairs: boolean
  score_entry: 'participants' | 'organizer'
  ziina_account: number | null
}

export interface GamesInput extends GameSettings {
  payment_link: string
  title: string
  description: string | null
  dates: string[]
  open_registration: boolean
}

export interface StatsDay {
  date: string
  new: number
  joined: number
  /** Left themselves or were removed. */
  left: number
}

export interface StatsGame {
  id: number
  title: string
  date: string
  status: TournamentRow['status']
  players: number
  max_players: number
  waitlist: number
  left: number
  removed: number
}

export interface Stats {
  players: {
    total: number
    /** Opened the bot or the app themselves. */
    came: number
    signed_up: number
    played: number
    returned: number
    can_write: number
    women: number
    men: number
    levels: { level: Level; count: number }[]
    came_without_game: number
    /** Whatever period is chosen on the page. */
    new_today: number
    new_week: number
    new_month: number
    unreachable: {
      id: number
      name: string
      username: string | null
      reason: 'never_came' | 'bot_closed' | 'no_telegram'
      /** On the roster or the waiting list of an upcoming game. */
      waiting_for_game: boolean
    }[]
    top: { id: number; name: string; games: number }[]
  }
  events: { new: number; joined: number; waitlisted: number; left: number; left_late: number; removed: number }
  days: StatsDay[]
  games: StatsGame[]
  messages: { sent: number; unreachable: number; failed: number; waiting: number }
}

export interface Me {
  id: number
  name: string
  today: string
}

export interface AssistantConnection {
  id: number
  name: string
  created_at: string
  last_used_at: string | null
}

const A = '/accounting'
const get = <T,>(url: string, params?: object) => api.get<T>(A + url, { params }).then((r) => r.data)

export const acc = {
  startLogin: () =>
    api.post<{ url: string; code: string; expires_in: number }>(`${A}/auth/start`).then((r) => r.data),
  loginStatus: () => get<{ status: 'pending' | 'approved' | 'denied' | 'expired' }>('/auth/status'),
  logout: () => api.post(`${A}/auth/logout`),
  me: () => get<Me>('/me'),
  /** Both days are included; null: no limit. */
  overview: (from: string | null, to: string | null) =>
    get<Overview>('/overview', { from: from ?? undefined, to: to ?? undefined }),
  stats: (from: string | null) => get<Stats>('/stats', from ? { from } : undefined),
  tournaments: () => get<Pick<TournamentRow, 'id' | 'title' | 'date' | 'status'>[]>('/tournaments'),
  tournament: (id: number) => get<TournamentDetail>(`/tournaments/${id}`),
  cash: () => get<Cash>('/cash'),
  savePlan: (id: number, plan: Plan) => api.put(`${A}/tournaments/${id}/plan`, plan),
  /** ziina: the account the money came to; neither ziina nor reception: cash. holder: the admin who took it. */
  recordFee: (id: number, playerId: number, fee: { amount?: number; ziina?: number; reception?: boolean; holder?: number; requestId?: string } = {}) =>
    api.put(`${A}/tournaments/${id}/fees/${playerId}`, {
      amount: fee.amount, ziina_account: fee.ziina, at_reception: fee.reception, cash_holder_id: fee.holder, request_id: fee.requestId,
    }),
  /** null: the usual price again. */
  setPrice: (id: number, playerId: number, amount: number | null) =>
    api.put(`${A}/tournaments/${id}/players/${playerId}/price`, { amount }),
  feeFromBalance: (id: number, playerId: number) =>
    api.post(`${A}/tournaments/${id}/fees/${playerId}/from-balance`),
  feeFreeGame: (id: number, playerId: number) =>
    api.post(`${A}/tournaments/${id}/fees/${playerId}/free-game`),
  freeGames: (playerId: number) => get<FreeGameGrant[]>(`/free-games/${playerId}`),
  giveFreeGames: (playerId: number, body: { games: number; valid_until: string | null; request_id: string }) =>
    api.post(`${A}/free-games/${playerId}`, body),
  takeBackFreeGames: (grantId: number) => api.delete(`${A}/free-games/grants/${grantId}`),
  balances: () => get<{ total: number; players: PlayerBalance[] }>('/balances'),
  balance: (playerId: number) => get<{ balance: number; moves: BalanceMove[] }>(`/balances/${playerId}`),
  changeBalance: (playerId: number, body: { amount: number; direction: 'in' | 'out'; request_id: string }) =>
    api.post<{ balance: number }>(`${A}/balances/${playerId}`, body),
  mergePlayer: (manualId: number, intoId: number) =>
    api.post(`${A}/balances/${manualId}/merge`, { into_id: intoId }),
  changes: () => get<Change[]>('/changes'),
  remind: (id: number) =>
    api.post<{ sent: number; unreachable: number }>(`${A}/tournaments/${id}/remind`).then((r) => r.data),
  close: (id: number) => api.post(`${A}/tournaments/${id}/close`),
  reopen: (id: number) => api.post(`${A}/tournaments/${id}/reopen`),
  saveEntry: (body: EntryInput, requestId: string, id?: number) =>
    id ? api.put(`${A}/entries/${id}`, body) : api.post(`${A}/entries`, { ...body, request_id: requestId }),
  pay: (id: number) => api.post(`${A}/entries/${id}/pay`),
  remove: (id: number) => api.delete(`${A}/entries/${id}`),
  assistant: () => get<{ url: string; connections: AssistantConnection[] }>('/assistant'),
  disconnectAssistant: (id: number) => api.delete(`${A}/assistant/${id}`),
  connectRequest: (request: string) =>
    api.post<{ name: string; site: string }>(`${A}/assistant/request`, { request }).then((r) => r.data),
  answerConnect: (request: string, allow: boolean) =>
    api.post<{ redirect: string }>(`${A}/assistant/answer`, { request, allow }).then((r) => r.data),
  ziinaAccounts: () => get<{ no: number; title: string }[]>('/ziina'),
  paymentLinks: () => get<RecentLink[]>('/games/payment-links'),
  lastGame: () => get<GameSettings | null>('/games/last'),
  createGames: (body: GamesInput) =>
    api.post<{ ids: number[] }>(`${A}/games`, body).then((r) => r.data.ids),
  openGame: (id: number) => api.post(`${A}/games/${id}/open`),
  deleteGame: (id: number) => api.delete(`${A}/games/${id}`),
  journal: (filters: JournalFilters, service: boolean, beforeId: number | null) =>
    get<{ rows: JournalRow[]; next: number | null }>('/journal', {
      ...filters, service, before_id: beforeId ?? undefined,
    }),
  exportJournal: (filters: JournalFilters) =>
    api.get<Blob>(`${A}/journal/export.csv`, { params: filters, responseType: 'blob', timeout: 120_000 })
      .then((r) => r.data),
  exportCsv: () => api.get<Blob>(`${A}/export.csv`, { responseType: 'blob' }).then((r) => r.data),
}

export function httpStatus(error: unknown): number | undefined {
  return isAxiosError(error) ? error.response?.status : undefined
}

export function errorText(error: unknown): string {
  const detail = isAxiosError(error) ? (error.response?.data as { detail?: unknown })?.detail : null
  return typeof detail === 'string' ? detail : 'Не получилось сохранить. Проверьте интернет и попробуйте ещё раз.'
}

// ── Formatting ───────────────────────────────────────────────────────────────

const NBSP = '\u00a0'

export function money(fils: number, sign = false): string {
  const abs = Math.abs(fils) / 100
  const digits = Number.isInteger(abs) ? 0 : 2
  const text = abs
    .toLocaleString('ru-RU', { minimumFractionDigits: digits, maximumFractionDigits: digits })
    .replace(/\s/g, NBSP)
  return (fils < 0 ? '−' : sign && fils > 0 ? '+' : '') + text
}

export const aed = (fils: number, sign = false) => `${money(fils, sign)}${NBSP}AED`

/** "1 250,50" → 125050; null when it is not an amount. */
export function parseAmount(text: string): number | null {
  const clean = text.replace(/\s/g, '').replace(',', '.')
  return /^\d{1,7}(\.\d{1,2})?$/.test(clean) ? Math.round(Number(clean) * 100) : null
}

export function plural(n: number, one: string, few: string, many: string): string {
  const d = n % 10
  const h = n % 100
  const word = d === 1 && h !== 11 ? one : d >= 2 && d <= 4 && (h < 12 || h > 14) ? few : many
  return `${n}${NBSP}${word}`
}

export const players = (n: number) => plural(n, 'игрок', 'игрока', 'игроков')

/** "2026-12-20" → "20.12" or "20.12.2026". */
export function day(iso: string, year = false): string {
  const [y, m, d] = iso.slice(0, 10).split('-')
  return d ? `${d}.${m}${year ? `.${y}` : ''}` : iso
}

/** "2026-12-20" and 7 → "2026-12-27". */
export function addDays(iso: string, n: number): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

/** The Monday of the week this day is in. */
export function monday(iso: string): string {
  return addDays(iso, -((new Date(`${iso.slice(0, 10)}T00:00:00Z`).getUTCDay() + 6) % 7))
}

export const CATEGORIES: Record<Category, string> = {
  courts: 'Корты',
  balls: 'Мячи',
  prizes: 'Призы',
  photo: 'Фото и видео',
  food: 'Вода и еда',
  other: 'Другое',
}

export const FORMATS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'На вылет',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
}

export function statusNote(t: Pick<TournamentRow, 'status' | 'started' | 'closed_at'>): string {
  if (t.closed_at) return 'закрыт'
  if (t.status === 'cancelled') return 'отменён'
  if (t.status === 'draft') return 'черновик'
  if (t.status === 'completed') return 'не закрыт'
  return t.started ? 'идёт' : 'идёт запись'
}

export function planCost(p: Plan): number {
  return Math.round(p.courts * p.hours * p.court_rate) + p.balls + p.prizes + p.photo + p.food + p.other
}
