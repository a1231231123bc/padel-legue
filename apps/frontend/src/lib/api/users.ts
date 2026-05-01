import { api } from '@/lib/apiClient'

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

export const usersApi = {
  me: () => api.get<User>('/users/me').then((r) => r.data),
  updateMe: (
    data: Partial<
      Pick<User, 'first_name' | 'last_name' | 'username' | 'photo_url' | 'level' | 'community_chat_id'>
    >,
  ) => api.patch<User>('/users/me', data).then((r) => r.data),
  deleteMe: () => api.delete('/users/me'),
}
