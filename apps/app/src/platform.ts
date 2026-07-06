// Capability layer — the seam that lets one UI run as PWA, native (Capacitor),
// or inside Telegram. For now only 'pwa' is implemented; native/telegram
// adapters plug in here later without touching pages.

export type Platform = 'pwa' | 'telegram' | 'ios' | 'android'

export function getPlatform(): Platform {
  const w = window as any
  if (w.Telegram?.WebApp?.initData) return 'telegram'
  if (w.Capacitor?.getPlatform) return w.Capacitor.getPlatform()
  return 'pwa'
}

export const platform = {
  name: getPlatform(),
  haptic() {
    if (navigator.vibrate) navigator.vibrate(8)
  },
}
