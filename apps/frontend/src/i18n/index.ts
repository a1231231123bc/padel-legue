/**
 * Lightweight i18n: the Russian text is the key, English comes from `en.ts`.
 *
 *   t('Турниры')                       → 'Tournaments' when English is on
 *   t('Осталось {n} мест', { n: 3 })   → 'Осталось 3 мест' / '3 spots left'
 *
 * Missing English entries fall back to Russian, so nothing ever renders empty.
 * The app root remounts on language change (see App.tsx), so plain `t()` calls
 * in render code pick the new language without a hook.
 */
import { create } from 'zustand'
import { EN } from './en'

export type Lang = 'ru' | 'en'
export const LANGS: { code: Lang; label: string; flag: string }[] = [
  { code: 'ru', label: 'Русский', flag: '🇷🇺' },
  { code: 'en', label: 'English', flag: '🇬🇧' },
]

const STORAGE_KEY = 'app_lang'
const RU_LIKE = ['ru', 'uk', 'be', 'kk', 'uz', 'ky', 'tg', 'hy', 'az', 'ka']

function detectLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'ru' || saved === 'en') return saved
  } catch {
    // storage unavailable
  }
  const tgUser = window.Telegram?.WebApp?.initDataUnsafe?.user as { language_code?: string } | undefined
  const code = (tgUser?.language_code || navigator.language || 'ru').toLowerCase().slice(0, 2)
  return RU_LIKE.includes(code) ? 'ru' : 'en'
}

function applyLang(lang: Lang) {
  if (typeof document !== 'undefined') document.documentElement.lang = lang
}

const initial = typeof window !== 'undefined' ? detectLang() : 'ru'
applyLang(initial)

interface LangState {
  lang: Lang
  setLang: (lang: Lang) => void
}

export const useLang = create<LangState>((set) => ({
  lang: initial,
  setLang: (lang) => {
    try {
      localStorage.setItem(STORAGE_KEY, lang)
    } catch {
      // ignore
    }
    applyLang(lang)
    set({ lang })
  },
}))

export function getLang(): Lang {
  return useLang.getState().lang
}

const missing = new Set<string>()

export function t(ru: string, vars?: Record<string, string | number>): string {
  let out = ru
  if (getLang() === 'en') {
    const en = EN[ru]
    if (en !== undefined) out = en
    else if (import.meta.env.DEV && /[А-Яа-яЁё]/.test(ru) && !missing.has(ru)) {
      missing.add(ru)
      console.warn('[i18n] missing EN:', ru)
    }
  }
  if (vars) {
    for (const [k, v] of Object.entries(vars)) out = out.split(`{${k}}`).join(String(v))
  }
  return out
}

/** Russian plural form picker + English singular/plural. `forms` = [one, few, many] in Russian. */
export function plural(n: number, ru: [string, string, string], en: [string, string]): string {
  if (getLang() === 'en') return Math.abs(n) === 1 ? en[0] : en[1]
  const a = Math.abs(n) % 100
  const b = a % 10
  if (a > 10 && a < 20) return ru[2]
  if (b > 1 && b < 5) return ru[1]
  if (b === 1) return ru[0]
  return ru[2]
}

/** BCP-47 locale for Intl / toLocaleDateString. */
export function locale(): string {
  return getLang() === 'en' ? 'en-GB' : 'ru-RU'
}

/** Alias of `t` for files where `t` is already a local name (e.g. a tournament). */
export const tr = t
