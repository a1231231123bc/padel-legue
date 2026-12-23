import { BRAND_NAME } from './theme'
import { tr } from '@/i18n'
// Telegram WebApp SDK helpers

declare global {
  interface Window {
    Telegram?: {
      WebApp: {
        initData: string
        initDataUnsafe: {
          user?: {
            id: number
            first_name: string
            last_name?: string
            username?: string
            photo_url?: string
          }
          start_param?: string
        }
        ready: () => void
        close: () => void
        expand: () => void
        openTelegramLink?: (url: string) => void
        openLink?: (url: string) => void
        setBottomBarColor?: (color: string) => void
        CloudStorage?: {
          getItem: (key: string, cb: (err: unknown, value?: string) => void) => void
          setItem: (key: string, value: string, cb?: (err: unknown, ok?: boolean) => void) => void
        }
        MainButton: {
          text: string
          show: () => void
          hide: () => void
          onClick: (fn: () => void) => void
          offClick: (fn: () => void) => void
          showProgress: (leaveActive?: boolean) => void
          hideProgress: () => void
          setParams: (params: {
            text?: string
            color?: string
            text_color?: string
            is_active?: boolean
            is_visible?: boolean
          }) => void
        }
        BackButton: {
          show: () => void
          hide: () => void
          onClick: (fn: () => void) => void
          offClick: (fn: () => void) => void
        }
        HapticFeedback: {
          impactOccurred: (style: 'light' | 'medium' | 'heavy' | 'rigid' | 'soft') => void
          notificationOccurred: (type: 'error' | 'success' | 'warning') => void
          selectionChanged: () => void
        }
        colorScheme: 'light' | 'dark'
        themeParams: Record<string, string>
        isExpanded: boolean
        viewportHeight: number
        viewportStableHeight: number
      }
    }
  }
}

export const tg = () => window.Telegram?.WebApp

export function initTelegram() {
  const webapp = tg()
  if (webapp) {
    document.documentElement.classList.add('tg-webapp')
    webapp.ready()
    webapp.expand()
    // Re-apply instance colours once Telegram is ready (header/background).
    if (document.documentElement.classList.contains('theme-bloom')) {
      void import('./theme').then((m) => m.applyTheme())
    }
  }
}

export function getTgUser() {
  return tg()?.initDataUnsafe?.user ?? null
}

export function getTgStartParam() {
  return tg()?.initDataUnsafe?.start_param ?? null
}

export function haptic(type: 'light' | 'medium' | 'success' | 'error' = 'light') {
  const webapp = tg()
  if (!webapp) return
  if (type === 'success') webapp.HapticFeedback.notificationOccurred('success')
  else if (type === 'error') webapp.HapticFeedback.notificationOccurred('error')
  else webapp.HapticFeedback.impactOccurred(type)
}

/**
 * Username of the instance's Telegram bot (without @). Each instance
 * (PadelBook, Bloom Padel, ...) sets it at build time. VITE_TG_BOT_USERNAME
 * is the older name of the same setting and is still honoured.
 */
export const TELEGRAM_BOT_USERNAME = (
  import.meta.env.VITE_TELEGRAM_BOT_USERNAME ||
  import.meta.env.VITE_TG_BOT_USERNAME ||
  'PadelBooking66_bot'
).replace('@', '')

export async function shareTournamentInvite(
  params: { title: string; entryCode: string; date: string; startTime: string }
): Promise<boolean> {
  const botUsername = TELEGRAM_BOT_USERNAME
  const appShortName = (import.meta.env.VITE_TELEGRAM_APP_SHORT_NAME ?? '').trim()
  const startParam = encodeURIComponent(`tournament_${params.entryCode}`)
  const startAppUrl = appShortName
    ? `https://t.me/${botUsername}/${appShortName}?startapp=${startParam}`
    : `https://t.me/${botUsername}?startapp=${startParam}`
  const text = `${params.title}\n${tr('Дата')}: ${params.date} ${params.startTime.slice(0, 5)}\n${tr('Код')}: ${params.entryCode}\n${tr('Присоединяйся к турниру в {brand}', { brand: BRAND_NAME })}`

  const shareUrl = `https://t.me/share/url?url=${encodeURIComponent(startAppUrl)}&text=${encodeURIComponent(text)}`
  const webapp = tg()

  try {
    if (webapp?.openTelegramLink) {
      webapp.openTelegramLink(shareUrl)
      return true
    }

    if (navigator.share) {
      await navigator.share({ title: tr('Турнир {brand}', { brand: BRAND_NAME }), text, url: startAppUrl })
      return true
    }

    await navigator.clipboard.writeText(`${text}\n${startAppUrl}`)
    return true
  } catch {
    return false
  }
}

/** Telegram CloudStorage: per user and bot, survives device changes and cleared WebView storage. */
export function cloudGet(key: string, timeoutMs = 1500): Promise<string | null> {
  const storage = tg()?.CloudStorage
  if (!storage || typeof storage.getItem !== 'function') return Promise.resolve(null)
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(null), timeoutMs)
    try {
      storage.getItem(key, (err, value) => {
        clearTimeout(timer)
        resolve(err ? null : value ?? null)
      })
    } catch {
      clearTimeout(timer)
      resolve(null)
    }
  })
}

export function cloudSet(key: string, value: string) {
  try {
    tg()?.CloudStorage?.setItem(key, value)
  } catch {
    /* ignore */
  }
}

/** Telegram ignores plain links in some clients, so hand them to its own API. */
export function openLink(e: Pick<Event, 'preventDefault'>, url: string) {
  const webapp = tg()
  if (!webapp?.openLink) return // the browser follows the href
  try {
    if (/^https?:\/\/t\.me\//.test(url) && webapp.openTelegramLink) webapp.openTelegramLink(url)
    else webapp.openLink(url)
    e.preventDefault()
  } catch {
    // the browser follows the href
  }
}
