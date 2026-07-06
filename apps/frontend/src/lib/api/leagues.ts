import { api } from '@/lib/apiClient'

export interface LeaguePublic {
  id: number
  slug: string
  name: string
  city: string | null
  members_count: number
  brand: string | null
  is_public: boolean
}

export interface Membership {
  league_id: number
  user_id: number
  role: string
  status: string
  level: string
  rating: number
  games_count: number
  wins_count: number
  joined_at: string
}

export const leaguesApi = {
  /** Public, active leagues for the onboarding picker. */
  listPublic: () => api.get<LeaguePublic[]>('/leagues').then((r) => r.data),

  /** Join a public league, optionally carrying the onboarding level. */
  join: (slug: string, level?: string) =>
    api.post<Membership>(`/leagues/${slug}/join`, { level }).then((r) => r.data),

  /** Leagues the current user belongs to. */
  myMemberships: () => api.get<Membership[]>('/leagues/me').then((r) => r.data),
}
