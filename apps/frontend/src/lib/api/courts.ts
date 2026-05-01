import { api } from '@/lib/apiClient'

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

export const courtsApi = {
  list: (court_type?: string) =>
    api.get<Court[]>('/courts/', { params: court_type ? { court_type } : {} }).then((r) => r.data),
  get: (id: number) =>
    api.get<Court>(`/courts/${id}`).then((r) => r.data),
  slots: (id: number, date: string) =>
    api.get<Slot[]>(`/courts/${id}/slots`, { params: { date } }).then((r) => r.data),
}
