/**
 * Padel League session tokens (phone/OAuth login).
 *
 * Stored in localStorage; attached as `Authorization: Bearer` by the shared
 * axios client. The backend prefers this over Telegram `X-Init-Data`, so once
 * a league session exists it takes precedence for all API calls.
 */

const ACCESS_KEY = 'pl_access_token'
const REFRESH_KEY = 'pl_refresh_token'

export function getAccessToken(): string | null {
  try {
    return localStorage.getItem(ACCESS_KEY)
  } catch {
    return null
  }
}

export function getRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

export function setTokens(access: string, refresh?: string | null): void {
  try {
    localStorage.setItem(ACCESS_KEY, access)
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh)
  } catch {
    /* ignore quota / privacy-mode failures */
  }
}

export function clearSession(): void {
  try {
    localStorage.removeItem(ACCESS_KEY)
    localStorage.removeItem(REFRESH_KEY)
  } catch {
    /* ignore */
  }
}

export function hasSession(): boolean {
  return !!getAccessToken()
}
