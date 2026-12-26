/**
 * Shared constants and pure helpers for the Tournament Detail page.
 * Extracted from the monolithic page file in 2026-05.
 */
import { tr } from '@/i18n'

import type { Tournament, TournamentMatch } from '@/lib/api'
import { isBloom } from '@/lib/theme'

export const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
  social_games: 'Social Games',
  escalera: 'Эскалера',
}

/** Format for display; groups of a split tournament may play different ones. */
export function formatLabel(t: Pick<Tournament, 'format' | 'level_groups'>): string {
  const formats = new Set(t.level_groups?.length ? t.level_groups.map((g) => g.format) : [t.format])
  if (formats.size > 1) return tr('По группам')
  const [format] = formats
  return tr(FORMAT_LABELS[format] ?? format)
}

/** Short human description of how leaderboard points are calculated. */
export const FORMAT_POINTS_HINT: Record<string, string> = {
  round_robin: 'Победа = 3 очка. При равенстве выше тот, у кого лучше разница геймов',
  americano: 'Очки = сумма геймов вашей пары',
  mexicano: 'Очки = сумма геймов; после раунда — пересортировка',
  king_of_court: 'Очки за корт: 1 = N, последний = 1. Победитель — целиком, проигравший — половину',
  escalera: 'Командные очки: финальный корт + 1 за каждую победу',
}

export const STATUS_LABEL: Record<string, string> = {
  draft: 'Черновик',
  registration: 'Регистрация',
  active: 'Активен',
  completed: 'Завершён',
  cancelled: 'Отменён',
}

export const STATUS_TEXT_CLASS: Record<string, string> = {
  draft: 'text-tg-muted',
  registration: 'text-tg-accent',
  active: 'text-[var(--status-active-fg)]',
  completed: 'text-[var(--status-completed-fg)]',
  cancelled: 'text-[var(--status-cancelled-fg)]',
}

export const PLAYER_LEVELS: Array<'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'> = [
  'D-', 'D', 'D+', 'C-', 'C', 'C+',
]

export type Tab = 'info' | 'matches' | 'leaderboard'

export function withAlpha(color: string, alpha: number): string {
  const value = color.trim()

  if (value.startsWith('#')) {
    const hex = value.slice(1)
    const normalized = hex.length === 3
      ? hex.split('').map((ch) => ch + ch).join('')
      : hex
    if (normalized.length === 6) {
      const r = parseInt(normalized.slice(0, 2), 16)
      const g = parseInt(normalized.slice(2, 4), 16)
      const b = parseInt(normalized.slice(4, 6), 16)
      return `rgba(${r}, ${g}, ${b}, ${alpha})`
    }
  }

  if (value.startsWith('rgb(')) {
    const inner = value.slice(4, -1)
    return `rgba(${inner}, ${alpha})`
  }

  if (value.startsWith('rgba(')) {
    const inner = value.slice(5, -1).split(',').slice(0, 3).join(',')
    return `rgba(${inner}, ${alpha})`
  }

  return `rgba(26, 29, 36, ${alpha})`
}

export function formatMetaDate(dateStr: string): string {
  const d = new Date(`${dateStr}T00:00:00`)
  const day = String(d.getDate()).padStart(2, '0')
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const year = d.getFullYear()
  return `${day}/${month}/${year}`
}

export function formatParticipationPrice(
  settings: Record<string, number | string | boolean> | undefined,
): string {
  const value =
    settings?.participation_price_aed
    ?? settings?.participation_price
    ?? settings?.entry_fee
    ?? settings?.price_per_player
    ?? settings?.price
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return `${value} AED`
  }
  if (typeof value === 'string' && value.trim()) {
    return value.trim()
  }
  return tr('Цена не указана')
}

/** Formats that draw each round from the results so far. */
export const LADDER_FORMATS = ['mexicano', 'king_of_court', 'escalera']
/** A match can end in a draw (same rule on the server). */
export const DRAW_FORMATS = ['americano', 'mexicano']
/** A result can be corrected in any round of these (same rule on the server). */
export const CORRECTABLE_FORMATS = ['round_robin', 'americano', ...LADDER_FORMATS]

/**
 * A match result on one line. Each team's score is stored from its own side
 * ("21-3" and "3-21"); showing both reads like two sets, so Bloom shows it
 * once: "21 : 3", by sets "6:4, 7:5".
 */
export function matchScore(m: Pick<TournamentMatch, 'score_team1' | 'score_team2'>): string {
  const both = `${m.score_team1 ?? '?'} : ${m.score_team2 ?? '?'}`
  const sets = (m.score_team1 ?? '').split(',').map((s) => /^\s*(\d+)-(\d+)\s*$/.exec(s))
  if (!isBloom || sets.some((s) => !s)) return both
  const separator = sets.length === 1 ? ' : ' : ':'
  return sets.map((s) => `${s![1]}${separator}${s![2]}`).join(', ')
}
