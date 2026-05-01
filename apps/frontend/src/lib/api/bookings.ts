import { api } from '@/lib/apiClient'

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

export const bookingsApi = {
  list: (status?: string) =>
    api.get<Booking[]>('/bookings/', { params: status ? { status } : {} }).then((r) => r.data),
  get: (id: number) =>
    api.get<Booking>(`/bookings/${id}`).then((r) => r.data),
  create: (data: BookingCreate) =>
    api.post<Booking>('/bookings/', data).then((r) => r.data),
  cancel: (id: number) =>
    api.post<Booking>(`/bookings/${id}/cancel`).then((r) => r.data),
}
