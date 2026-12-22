/**
 * Instance theme. Each instance picks its look at build time:
 *   VITE_THEME=bloom  → Bloom Padel community look (burgundy, Playfair titles)
 *   (unset)           → default PadelBook look
 * In dev builds `?theme=bloom` in the URL also switches it, for previews.
 */
const BUILD_THEME = String(import.meta.env.VITE_THEME ?? '').trim().toLowerCase()

function resolveTheme(): string {
  if (import.meta.env.DEV && typeof window !== 'undefined') {
    const fromUrl = new URLSearchParams(window.location.search).get('theme')
    if (fromUrl) {
      sessionStorage.setItem('dev_theme', fromUrl)
      return fromUrl
    }
    const saved = sessionStorage.getItem('dev_theme')
    if (saved) return saved
  }
  return BUILD_THEME
}

export const THEME = resolveTheme()
export const isBloom = THEME === 'bloom'

export const BLOOM = {
  bg: '#421826',
  deep: '#3A1420',
  card: '#4C2131',
  border: '#6E3A4C',
  selected: '#5E2A3C',
  text: '#F0DFD8',
  muted: '#D2BCBC',
  faint: '#BC9EA4',
  accent: '#F5689B',
  fill: '#8F2752',
  fillBorder: '#C4587F',
  onAccent: '#FFF3EE',
  ornament: '#C67C95',
} as const

/** Brand name shown in UI copy for this instance. */
export const BRAND_NAME = isBloom ? 'Bloom Padel' : 'PadelBook'

// Telegram writes its own palette into these variables (inline on <html>) and
// many components read them directly, so the Bloom palette is written there too.
const TG_THEME_VARS: Record<string, string> = {
  '--tg-theme-bg-color': BLOOM.bg,
  '--tg-theme-secondary-bg-color': BLOOM.card,
  '--tg-theme-section-bg-color': BLOOM.card,
  '--tg-theme-header-bg-color': BLOOM.bg,
  '--tg-theme-bottom-bar-bg-color': BLOOM.deep,
  '--tg-theme-text-color': BLOOM.text,
  '--tg-theme-hint-color': BLOOM.muted,
  '--tg-theme-subtitle-text-color': BLOOM.muted,
  '--tg-theme-section-header-text-color': BLOOM.muted,
  '--tg-theme-section-separator-color': BLOOM.border,
  '--tg-theme-link-color': BLOOM.accent,
  '--tg-theme-accent-text-color': BLOOM.accent,
  '--tg-theme-button-color': BLOOM.fill,
  '--tg-theme-button-text-color': BLOOM.onAccent,
  '--tg-theme-destructive-text-color': '#F2A08F',
}

function writeTelegramVars() {
  const style = document.documentElement.style
  for (const [name, value] of Object.entries(TG_THEME_VARS)) style.setProperty(name, value)
}

let themeListenerAttached = false

export function applyTheme() {
  if (!isBloom) return
  const root = document.documentElement
  root.classList.add('theme-bloom')
  writeTelegramVars()
  document.title = 'Bloom Padel'
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', BLOOM.bg)

  if (!document.getElementById('bloom-fonts')) {
    const link = document.createElement('link')
    link.id = 'bloom-fonts'
    link.rel = 'stylesheet'
    link.href = 'https://fonts.googleapis.com/css2?family=Playfair+Display:wght@500;600;700&display=swap'
    document.head.appendChild(link)
  }

  const webapp = window.Telegram?.WebApp as
    | (NonNullable<Window['Telegram']>['WebApp'] & {
        setHeaderColor?: (c: string) => void
        setBackgroundColor?: (c: string) => void
      })
    | undefined
  try {
    webapp?.setHeaderColor?.(BLOOM.bg)
    webapp?.setBackgroundColor?.(BLOOM.bg)
    webapp?.setBottomBarColor?.(BLOOM.deep)
  } catch {
    // older Telegram clients
  }

  const onEvent = (webapp as unknown as { onEvent?: (e: string, cb: () => void) => void } | undefined)?.onEvent
  if (onEvent && !themeListenerAttached) {
    themeListenerAttached = true
    // Telegram rewrites its variables on theme change; put ours back after it.
    onEvent.call(webapp, 'themeChanged', () => window.setTimeout(writeTelegramVars, 0))
  }
}
