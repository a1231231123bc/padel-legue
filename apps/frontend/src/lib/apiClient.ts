import { getLang } from '@/i18n'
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

/** Public address of an announcement picture. */
export const announcementImageUrl = (token: string) =>
  `${BASE_URL}/api/v1/announcement-images/${token}.jpg`

export const api = axios.create({
  baseURL: `${BASE_URL}/api/v1`,
})

api.interceptors.request.use((config) => {
  const initData = getInitData()
  if (initData) {
    config.headers['X-Init-Data'] = initData
  }
  // Server-side texts (errors, notifications) follow the app language.
  config.headers['X-Lang'] = getLang()
  return config
})

/** @deprecated alias of `api` — payments now hosted on the same backend. */
export const paymentsApi = api
