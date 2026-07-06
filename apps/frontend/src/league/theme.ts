/** Padel League color helpers — role/level ramps + hex utilities. */

export const BRAND = '#E5484D'

export const ROLE_COLORS = {
  player: '#E5484D',
  organizer: '#E5A13A',
  owner: '#5B8DEF',
} as const

export type RoleKey = keyof typeof ROLE_COLORS

/** Skill ramp D- → C+ (code, color, one-word label), from the design system. */
export const LEVELS: Array<{ code: string; color: string; label: string }> = [
  { code: 'D-', color: '#7C828C', label: 'старт' },
  { code: 'D', color: '#5B8DEF', label: 'база' },
  { code: 'D+', color: '#3FB6C6', label: 'уверенно' },
  { code: 'C-', color: '#35C88F', label: 'опыт' },
  { code: 'C', color: '#E5A13A', label: 'сильный' },
  { code: 'C+', color: '#E5644D', label: 'топ' },
]

/** `#RRGGBB` + alpha → `rgba(...)`. */
export function hexA(hex: string, a: number): string {
  const n = hex.replace('#', '')
  const r = parseInt(n.slice(0, 2), 16)
  const g = parseInt(n.slice(2, 4), 16)
  const b = parseInt(n.slice(4, 6), 16)
  return `rgba(${r},${g},${b},${a})`
}

/** Multiply channels by factor (<1 darkens) → `#RRGGBB`. */
export function darken(hex: string, f: number): string {
  const n = hex.replace('#', '')
  const ch = [0, 2, 4].map((i) =>
    Math.max(0, Math.min(255, Math.round(parseInt(n.slice(i, i + 2), 16) * f))),
  )
  return '#' + ch.map((x) => x.toString(16).padStart(2, '0')).join('')
}

/** Russian pluralization for a count (1 игрок / 2 игрока / 5 игроков). */
export function plural(n: number, one: string, few: string, many: string): string {
  const mod10 = n % 10
  const mod100 = n % 100
  if (mod10 === 1 && mod100 !== 11) return one
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return few
  return many
}
