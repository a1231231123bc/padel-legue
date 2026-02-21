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
    webapp.ready()
    webapp.expand()
  }
}

export function getTgUser() {
  return tg()?.initDataUnsafe?.user ?? null
}

export function haptic(type: 'light' | 'medium' | 'success' | 'error' = 'light') {
  const webapp = tg()
  if (!webapp) return
  if (type === 'success') webapp.HapticFeedback.notificationOccurred('success')
  else if (type === 'error') webapp.HapticFeedback.notificationOccurred('error')
  else webapp.HapticFeedback.impactOccurred(type)
}
