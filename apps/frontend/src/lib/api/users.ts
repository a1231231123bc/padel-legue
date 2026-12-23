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
  /** Own profile only: an admin may switch between admin and regular player.
   *  With god mode off `role` comes as 'user'. */
  can_god_mode?: boolean
  god_mode?: boolean
  /** Own profile only: draw the app in the holiday theme. */
  holiday_theme?: boolean
  /** Own profile only: set for those who may switch the theme, null for the rest. */
  theme_scope?: ThemeScope | null
  community_chat_id: number | null
  is_active: boolean
  games_count: number
  wins_count: number
  rating: number
  /** Level band of the rating (D- … C+, B) */
  rating_level?: UserLevel | 'B' | null
  /** 'female' | 'male' | null — used by mixed-pairs tournaments */
  gender?: 'female' | 'male' | null
  language?: 'ru' | 'en' | null
}

/** Who sees the holiday theme. */
export type ThemeScope = 'off' | 'me' | 'all'

export type UserLevel = User['level']

/** Level band a rating falls into (club table): D- … C+, plus B from 4.75 */
export type RatingLevel = UserLevel | 'B'

export interface RatingEntry {
  /** null until the player has played a rated match */
  rank: number | null
  user_id: number
  first_name: string
  last_name: string | null
  username: string | null
  photo_url: string | null
  level: UserLevel
  /** Global rating on the 1.0–7.0 padel scale */
  rating: number
  rating_level: RatingLevel
  games_count: number
  wins_count: number
  /** Rating change over the last 30 days */
  delta_30d: number
}

export interface RatingBoard {
  total: number
  players: RatingEntry[]
  me: RatingEntry | null
}

export const usersApi = {
  rating: (params: { level?: RatingLevel; limit?: number; offset?: number } = {}) =>
    api.get<RatingBoard>('/users/rating', { params }).then((r) => r.data),
  me: () => api.get<User>('/users/me').then((r) => r.data),
  updateMe: (
    data: Partial<
      Pick<User, 'first_name' | 'last_name' | 'username' | 'photo_url' | 'level' | 'community_chat_id' | 'gender' | 'language' | 'god_mode'>
    >,
  ) => api.patch<User>('/users/me', data).then((r) => r.data),
  switchTheme: (scope: ThemeScope) => api.put<User>('/users/me/theme', { scope }).then((r) => r.data),
  deleteMe: () => api.delete('/users/me'),
}
