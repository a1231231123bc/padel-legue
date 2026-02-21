import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

// Dev mode: use telegram_id from URL param or fallback to 12345
function getInitData(): string {
  const params = new URLSearchParams(window.location.search)
  const devId = params.get('dev_id') ?? '12345'
  // In real TMA: window.Telegram?.WebApp?.initData
  const tgInitData = window.Telegram?.WebApp?.initData
  if (tgInitData) return tgInitData
  return `dev:${devId}`
}

export const api = axios.create({
  baseURL: `${BASE_URL}/api/v1`,
})

api.interceptors.request.use((config) => {
  config.headers['X-Init-Data'] = getInitData()
  return config
})

// Types
export interface Court {
  id: number
  name: string
  description: string | null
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
