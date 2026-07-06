import { api } from '@/lib/apiClient'

export type AuthProvider = 'dev' | 'telegram' | 'phone' | 'apple' | 'google' | 'vk'

export interface LeagueUser {
  id: number
  first_name: string
  last_name: string | null
  username: string | null
  photo_url: string | null
  phone: string | null
  city: string | null
  level: string | null
  role: string | null
  profile_complete: boolean
}

export interface TokenPair {
  access_token: string
  refresh_token: string | null
  token_type: string
}

export interface PhoneRequestResult {
  phone: string
  expires_in: number
  resend_in: number
  /** Present only in development (backend `otp_dev_echo`). */
  dev_code?: string | null
}

export interface LoginResult {
  tokens: TokenPair
  user: LeagueUser
}

export interface ProfileUpdate {
  first_name?: string
  last_name?: string | null
  city?: string | null
  photo_url?: string | null
  level?: string | null
}

export const leagueAuthApi = {
  /** Which login methods are wired — controls which buttons render. */
  providers: () =>
    api.get<Record<AuthProvider, boolean>>('/auth/providers').then((r) => r.data),

  /** Send an SMS login code to a phone number. */
  requestCode: (phone: string) =>
    api
      .post<PhoneRequestResult>('/auth/phone/request', { phone })
      .then((r) => r.data),

  /** Verify the SMS code → returns a JWT session + the user. */
  verifyCode: (phone: string, code: string) =>
    api
      .post<LoginResult>('/auth/phone/verify', { phone, code })
      .then((r) => r.data),

  /** Current league user (uses the stored Bearer token). */
  me: () => api.get<LeagueUser>('/auth/me').then((r) => r.data),

  /** Update the onboarding profile (name, city, photo, level). */
  updateProfile: (data: ProfileUpdate) =>
    api.patch<LeagueUser>('/auth/profile', data).then((r) => r.data),
}

/** Best-effort extraction of a backend error message (`{detail: "..."}`). */
export function authErrorMessage(err: unknown, fallback = 'Что-то пошло не так'): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  return fallback
}
