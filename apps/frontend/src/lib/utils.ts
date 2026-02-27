import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatDate(dateStr: string): string {
  const d = new Date(dateStr + 'T00:00:00')
  return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', weekday: 'short' })
}

export function formatDateShort(dateStr: string): { day: string; month: string } {
  const d = new Date(dateStr + 'T00:00:00')
  return {
    day: d.getDate().toString(),
    month: d.toLocaleDateString('ru-RU', { month: 'short' }),
  }
}

export function formatTime(timeStr: string): string {
  // "15:00:00" → "15:00"
  return timeStr.slice(0, 5)
}

export function initials(firstName: string, lastName?: string | null): string {
  const f = firstName?.[0] ?? ''
  const l = lastName?.[0] ?? ''
  const result = (f + l).toUpperCase()
  return result || '?'
}

export const AMENITY_LABELS: Record<string, string> = {
  shower: 'Душ',
  parking: 'Парковка',
  cafe: 'Кафе',
  equipment_rental: 'Аренда',
  locker: 'Шкафчики',
}

export const COURT_TYPE_LABELS: Record<string, string> = {
  indoor: 'Крытый',
  outdoor: 'Открытый',
}

/** Level rank for sorting: higher = stronger. C+ > C > C- > D+ > D > D- */
export const LEVEL_RANK: Record<string, number> = {
  'D-': 0, D: 1, 'D+': 2, 'C-': 3, C: 4, 'C+': 5,
}

export const STATUS_LABELS: Record<string, { label: string; className: string }> = {
  confirmed: { label: 'Подтверждено', className: 'bg-tg-accent/10 text-tg-accent' },
  pending: { label: 'Ожидание', className: 'bg-yellow-500/10 text-yellow-400' },
  cancelled: { label: 'Отменено', className: 'bg-red-500/10 text-red-400' },
  completed: { label: 'Завершено', className: 'bg-tg-muted/10 text-tg-muted' },
}
