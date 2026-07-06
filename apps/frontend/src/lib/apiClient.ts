/**
 * Single backend axios client + Telegram initData injection.
 *
 * Until 2026-05 we kept a separate `paymentsApi` axios pointed at the
 * payments microservice. After the merge into the modular monolith,
 * payments lives at `${BASE_URL}/api/v1/payments` on the same backend.
 * `paymentsApi` is kept as an alias of `api` for backward compatibility
 * — feel free to drop it once all imports are migrated.
 */
import axios from 'axios'

import { getAccessToken } from '@/lib/leagueSession'

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export function getInitData(): string {
  const tgInitData = window.Telegram?.WebApp?.initData
  if (tgInitData) return tgInitData

  // Local development fallback only
  if (import.meta.env.DEV) {
    const params = new URLSearchParams(window.location.search)
    const devId = params.get('dev_id') ?? '12345'
    return `dev:${devId}`
  }

  return ''
}

export const api = axios.create({
  baseURL: `${BASE_URL}/api/v1`,
})

api.interceptors.request.use((config) => {
  // Padel League session (phone/OAuth) takes precedence: the backend checks
  // Bearer before Telegram initData. Falls back to initData for the legacy
  // Telegram Mini App when no league session exists.
  const token = getAccessToken()
  if (token) {
    config.headers['Authorization'] = `Bearer ${token}`
  }
  const initData = getInitData()
  if (initData) {
    config.headers['X-Init-Data'] = initData
  }
  return config
})

/** @deprecated alias of `api` — payments now hosted on the same backend. */
export const paymentsApi = api
