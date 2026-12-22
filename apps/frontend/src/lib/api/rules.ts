import { api } from '@/lib/apiClient'

export interface RulesTexts {
  ru: string
  en: string
}

export const rulesApi = {
  /** Texts saved by the admins; null while they have not saved any. */
  get: () => api.get<{ ru: string | null; en: string | null }>('/rules').then((r) => r.data),
  save: (texts: RulesTexts) => api.put<RulesTexts>('/rules', texts).then((r) => r.data),
}
