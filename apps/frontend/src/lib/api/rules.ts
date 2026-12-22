import { api } from '@/lib/apiClient'

export const rulesApi = {
  /** Club rules written by the admins; an empty string while there are none. */
  get: () => api.get<{ text: string }>('/rules').then((r) => r.data.text),
  save: (text: string) => api.put<{ text: string }>('/rules', { text }).then((r) => r.data.text),
}
