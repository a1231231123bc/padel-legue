/**
 * Shared axios instances + Telegram initData header injection.
 *
 * Two clients:
 *  - `api`         → main backend (`/api/v1` on backend service)
 *  - `paymentsApi` → payments microservice (`/api/v1` on payments service)
 *
 * Both attach `X-Init-Data` from Telegram WebApp on every request.
 */
import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const PAYMENTS_URL = import.meta.env.VITE_PAYMENTS_URL ?? 'http://localhost:8001'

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
  const initData = getInitData()
  if (initData) {
    config.headers['X-Init-Data'] = initData
  }
  return config
})

export const paymentsApi = axios.create({
  baseURL: `${PAYMENTS_URL}/api/v1`,
})

paymentsApi.interceptors.request.use((config) => {
  const initData = getInitData()
  if (initData) {
    config.headers['X-Init-Data'] = initData
  }
  return config
})
