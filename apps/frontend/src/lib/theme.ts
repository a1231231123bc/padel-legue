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

/** Bloom's own look, or the holiday one («Рождество в Дубае») drawn over it. */
export type Skin = 'bloom' | 'xmas'

type Palette = Record<
  'bg' | 'deep' | 'card' | 'border' | 'text' | 'muted' | 'accent' | 'fill' | 'onAccent',
  string
>

// Plain colours, for Telegram's own interface and for `${color}15`. Everything
// drawn in the app takes the same values from the --bloom-* variables of
// index.css: keep the two in step.
const PALETTES: Record<Skin, Palette> = {
  bloom: {
    bg: '#421826',
    deep: '#3A1420',
    card: '#4C2131',
    border: '#6E3A4C',
    text: '#F0DFD8',
    muted: '#D2BCBC',
    accent: '#F5689B',
    fill: '#8F2752',
    onAccent: '#FFF3EE',
  },
  xmas: {
    bg: '#1D1A38',
    deep: '#2B1226',
    card: '#33234A',
    border: '#5D4468',
    text: '#F0DFD8',
    muted: '#D3C4D6',
    accent: '#F3C577',
    fill: '#8F2752',
    onAccent: '#FFF3EE',
  },
}
export const BLOOM_HEX = PALETTES.bloom

export const BLOOM = {
  deep: 'var(--bloom-deep)',
  card: 'var(--bloom-card)',
  border: 'var(--bloom-border)',
  ornament: 'var(--bloom-ornament)',
} as const

/** Brand name shown in UI copy for this instance. */
export const BRAND_NAME = isBloom ? 'Bloom Padel' : 'PadelBook'

// Telegram writes its own palette into these variables (inline on <html>) and
// many components read them directly, so the Bloom palette is written there too.
const tgThemeVars = (p: Palette): Record<string, string> => ({
  '--tg-theme-bg-color': p.bg,
  '--tg-theme-secondary-bg-color': p.card,
  '--tg-theme-section-bg-color': p.card,
  '--tg-theme-header-bg-color': p.bg,
  '--tg-theme-bottom-bar-bg-color': p.deep,
  '--tg-theme-text-color': p.text,
  '--tg-theme-hint-color': p.muted,
  '--tg-theme-subtitle-text-color': p.muted,
  '--tg-theme-section-header-text-color': p.muted,
  '--tg-theme-section-separator-color': p.border,
  '--tg-theme-link-color': p.accent,
  '--tg-theme-accent-text-color': p.accent,
  '--tg-theme-button-color': p.fill,
  '--tg-theme-button-text-color': p.onAccent,
  '--tg-theme-destructive-text-color': '#F2A08F',
})

let currentSkin: Skin = 'bloom'

function writeTelegramVars() {
  const style = document.documentElement.style
  for (const [name, value] of Object.entries(tgThemeVars(PALETTES[currentSkin]))) style.setProperty(name, value)
}

let themeListenerAttached = false

/** Paints the app and Telegram's bars around it. Bloom only. */
export function applySkin(skin: Skin) {
  if (!isBloom) return
  currentSkin = skin
  const palette = PALETTES[skin]
  document.documentElement.classList.toggle('theme-xmas', skin === 'xmas')
  writeTelegramVars()
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', palette.bg)
  const webapp = window.Telegram?.WebApp as
    | (NonNullable<Window['Telegram']>['WebApp'] & {
        setHeaderColor?: (c: string) => void
        setBackgroundColor?: (c: string) => void
      })
    | undefined
  try {
    webapp?.setHeaderColor?.(palette.bg)
    webapp?.setBackgroundColor?.(palette.bg)
    webapp?.setBottomBarColor?.(palette.deep)
  } catch {
    // older Telegram clients
  }
}

export function applyTheme() {
  if (!isBloom) return
  document.documentElement.classList.add('theme-bloom')
  applySkin('bloom')
  document.title = 'Bloom Padel'

  if (!document.getElementById('bloom-fonts')) {
    const link = document.createElement('link')
    link.id = 'bloom-fonts'
    link.rel = 'stylesheet'
    link.href = 'https://fonts.googleapis.com/css2?family=Playfair+Display:wght@500;600;700&display=swap'
    document.head.appendChild(link)
  }

  const webapp = window.Telegram?.WebApp
  const onEvent = (webapp as unknown as { onEvent?: (e: string, cb: () => void) => void } | undefined)?.onEvent
  if (onEvent && !themeListenerAttached) {
    themeListenerAttached = true
    // Telegram rewrites its variables on theme change; put ours back after it.
    onEvent.call(webapp, 'themeChanged', () => window.setTimeout(writeTelegramVars, 0))
  }
}
