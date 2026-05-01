import { api } from '@/lib/apiClient'

export interface AppNotification {
  id: number
  type: string
  title: string
  body: string | null
  link_url: string | null
  is_read: boolean
  created_at: string
}

export const notificationsApi = {
  list: (limit = 100) =>
    api.get<AppNotification[]>('/notifications/', { params: { limit } }).then((r) => r.data),
  unreadCount: () =>
    api.get<{ count: number }>('/notifications/unread-count').then((r) => r.data),
  markRead: (id: number) =>
    api.post<AppNotification>(`/notifications/${id}/read`).then((r) => r.data),
  markAllRead: () =>
    api.post<{ updated: number }>('/notifications/read-all').then((r) => r.data),
}
