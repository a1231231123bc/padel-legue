import { useState, type TouchEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Trash2 } from 'lucide-react'
import { type Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { BLOOM, isBloom } from '@/lib/theme'
import { tr, getLang } from '@/i18n'

const FORMAT_LABELS: Record<string, string> = {
  round_robin: 'Круговой',
  single_elimination: 'Олимпийка',
  americano: 'Американо',
  mexicano: 'Мексикано',
  king_of_court: 'Король корта',
  doubles_matches: 'Парные матчи',
  social_games: 'Social Games',
  escalera: 'Escalera',
}

const MAX_SWIPE_REVEAL = 92
const SWIPE_OPEN_THRESHOLD = 56
const SWIPE_DRAG_THRESHOLD = 12

function formatMetaDateTime(dateStr: string, startTime: string): string {
  const d = new Date(`${dateStr}T00:00:00`)
  const day = String(d.getDate()).padStart(2, '0')
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const year = d.getFullYear()
  const time = startTime?.slice(0, 5) ?? '00:00'
  return `${day}/${month}/${year} • ${time}`
}

function formatParticipationPrice(t: Tournament): string {
  const settings = t.format_settings ?? {}
  const rawPrice = settings.participation_price_aed ?? settings.participation_price ?? settings.entry_fee ?? settings.price_per_player ?? settings.price
  if (typeof rawPrice === 'number' && Number.isFinite(rawPrice)) return `${rawPrice} AED`
  if (typeof rawPrice === 'string' && rawPrice.trim()) return rawPrice.trim()
  return ''
}

function bloomMeta(t: Tournament): string {
  return [t.venue_name, tr(FORMAT_LABELS[t.format] ?? t.format), `${t.min_level} / ${t.max_level}`]
    .filter(Boolean)
    .join(' · ')
}

function bloomStatus(t: Tournament, spotsLeft: number, isParticipating: boolean): string {
  if (t.status === 'cancelled') return tr('Отменён')
  if (t.status === 'active') return tr('Идёт')
  if (t.status === 'completed') return tr('Завершён')
  if (t.status === 'draft') return tr('Черновик')
  if (isParticipating) return tr('Участвую')
  return spotsLabel(spotsLeft)
}

function placesWord(n: number): string {
  const m = n % 100
  const m10 = n % 10
  if (getLang() === 'en') return n === 1 ? 'spot' : 'spots'
  if (m10 === 1 && m !== 11) return tr('место')
  if (m10 >= 2 && m10 <= 4 && (m < 10 || m >= 20)) return tr('места')
  return tr('мест')
}

function slotsTone(spotsLeft: number): string {
  if (spotsLeft <= 1) return 'text-red-400'
  if (spotsLeft <= 4) return 'text-yellow-400'
  return 'text-tg-accent'
}

function spotsLabel(spotsLeft: number): string {
  if (spotsLeft <= 0) return tr('Лист ожидания')
  if (getLang() === 'en') return `${spotsLeft} ${spotsLeft === 1 ? 'spot' : 'spots'} left`
  const n = spotsLeft % 100
  const n10 = n % 10
  if (n10 === 1 && n !== 11) return `Осталось ${spotsLeft} место`
  if (n10 >= 2 && n10 <= 4 && (n < 10 || n >= 20)) return `Осталось ${spotsLeft} места`
  return `Осталось ${spotsLeft} мест`
}

export function TournamentListCardSkeleton({ chatList = false }: { chatList?: boolean }) {
  return (
    <div
      className={cn(
        'animate-pulse',
        chatList ? 'px-0 py-3 min-h-0' : 'rounded-tg p-4 border min-h-[148px]',
      )}
      style={{
        backgroundColor: chatList ? 'var(--tg-bg)' : 'var(--tg-theme-secondary-bg-color, var(--tg-bg))',
        borderColor: chatList ? 'transparent' : 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
      }}
    >
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <div className="h-5 w-36 rounded bg-white/10" />
          <div className="h-5 w-28 rounded-full bg-white/10" />
        </div>

        <div className="h-6 w-[70%] rounded bg-white/10" />

        <div className="h-5 w-[64%] rounded bg-white/10" />

        <div className="inline-flex items-center">
          <div className="h-5 w-24 rounded bg-white/10" />
          <div className="h-2.5 w-2.5 mx-1.5 rounded-full bg-white/10" />
          <div className="h-5 w-16 rounded bg-white/10" />
          <div className="h-2.5 w-2.5 mx-1.5 rounded-full bg-white/10" />
          <div className="h-5 w-20 rounded bg-white/10" />
        </div>
      </div>
    </div>
  )
}

export function TournamentListCard(
  { t, canDelete = false, deleting = false, onDelete, chatList = false, isParticipating = false }:
  { t: Tournament; canDelete?: boolean; deleting?: boolean; onDelete?: (t: Tournament) => void; chatList?: boolean; isParticipating?: boolean }
) {
  const navigate = useNavigate()
  const spotsLeft = Math.max(0, t.max_participants - t.participant_count)
  const priceLabel = formatParticipationPrice(t)
  const [translateX, setTranslateX] = useState(0)
  const [startX, setStartX] = useState<number | null>(null)
  const [startOffset, setStartOffset] = useState(0)
  const [isDragging, setIsDragging] = useState(false)
  const [hasDragged, setHasDragged] = useState(false)

  function handleTouchStart(event: TouchEvent<HTMLDivElement>) {
    if (!canDelete) return
    const x = event.touches[0]?.clientX
    if (typeof x !== 'number') return
    setStartX(x)
    setStartOffset(translateX)
    setIsDragging(true)
    setHasDragged(false)
  }

  function handleTouchMove(event: TouchEvent<HTMLDivElement>) {
    if (!canDelete || !isDragging || startX === null) return
    const x = event.touches[0]?.clientX
    if (typeof x !== 'number') return
    const delta = x - startX
    const next = Math.max(-MAX_SWIPE_REVEAL, Math.min(0, startOffset + delta))
    if (Math.abs(next - startOffset) > SWIPE_DRAG_THRESHOLD) setHasDragged(true)
    setTranslateX(next)
  }

  function handleTouchEnd() {
    if (!canDelete || !isDragging) return
    setIsDragging(false)
    setStartX(null)
    const shouldOpen = Math.abs(translateX) > SWIPE_OPEN_THRESHOLD
    setTranslateX(shouldOpen ? -MAX_SWIPE_REVEAL : 0)
  }

  function handleCardClick() {
    if (hasDragged) {
      setHasDragged(false)
      return
    }
    if (translateX !== 0) {
      setTranslateX(0)
      return
    }
    navigate(`/tournaments/${t.id}`)
  }

  const bloomDate = `${t.date.split('-').reverse().join('.')} · ${t.start_time?.slice(0, 5) ?? ''}`

  const bloomBody = chatList ? (
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[12px] font-semibold tracking-[0.14em] uppercase text-tg-muted">{bloomDate}</p>
        <p className={cn('text-[13px]', isParticipating || (t.status === 'registration' && spotsLeft > 0) ? 'text-tg-accent font-semibold' : 'text-tg-muted')}>
          {bloomStatus(t, spotsLeft, isParticipating)}
        </p>
      </div>
      <p className="text-tg-text font-semibold text-[19px] leading-tight">{t.title}</p>
      <p className="text-[13px] text-tg-muted truncate">{bloomMeta(t)}</p>
    </div>
  ) : (
    <>
      <div style={{ position: 'absolute', top: -14, left: '50%', transform: 'translateX(-50%)' }}>
        <span className="bloom-pill">{bloomDate}</span>
      </div>
      <div className="flex items-stretch gap-3">
        <div className="flex-1 min-w-0 flex flex-col gap-1">
          <p className="text-tg-text font-semibold text-[19px] leading-tight">{t.title}</p>
          {t.venue_name && <p className="text-[13px] text-tg-muted truncate">{t.venue_name}</p>}
          <p className="text-[13px] text-tg-muted truncate">
            {tr(FORMAT_LABELS[t.format] ?? t.format)} · {t.min_level} / {t.max_level}
            {priceLabel ? ` · ${priceLabel}` : ''}
          </p>
        </div>
        <div className="flex flex-col items-center justify-center pl-4 border-l border-tg-border min-w-[64px]">
          {t.status === 'registration' && !isParticipating && spotsLeft > 0 ? (
            <>
              <span className="text-[26px] font-medium text-tg-accent leading-none tabular-nums">{spotsLeft}</span>
              <span className="text-[11px] text-tg-muted mt-1">{placesWord(spotsLeft)}</span>
            </>
          ) : (
            <span className="text-[12px] font-semibold text-tg-accent text-center leading-tight">
              {bloomStatus(t, spotsLeft, isParticipating)}
            </span>
          )}
        </div>
      </div>
    </>
  )

  return (
    <div className={cn('relative overflow-hidden', !chatList && 'rounded-tg', isBloom && !chatList && 'pt-[14px] rounded-none')}>
      {canDelete && (
        <div className={cn(
          'absolute inset-y-0 right-0 w-[92px] bg-red-500/15 border border-red-500/35 flex items-center justify-center',
          !chatList && 'rounded-tg',
          isBloom && !chatList && 'top-[14px] rounded-[14px]',
        )}>
          <button
            onClick={(event) => {
              event.stopPropagation()
              onDelete?.(t)
            }}
            disabled={deleting}
            className="inline-flex flex-col items-center gap-1 text-red-300 active:opacity-70 disabled:opacity-50"
            aria-label={tr('Удалить турнир')}
          >
            <Trash2 className="h-4 w-4" strokeWidth={2} />
            <span className="text-[10px] font-bold">{deleting ? '...' : tr('Удалить')}</span>
          </button>
        </div>
      )}

      <div
        className={cn(
          'cursor-pointer',
          chatList ? 'px-0 py-3 min-h-0 border-0 rounded-none' : isBloom ? 'relative rounded-[14px] px-4 pt-6 pb-4 border' : 'rounded-tg p-4 min-h-[148px] border',
          !isDragging && 'transition-transform duration-200',
        )}
        style={{
          transform: `translateX(${canDelete ? translateX : 0}px)`,
          backgroundColor: chatList ? 'var(--tg-bg)' : isBloom ? BLOOM.card : 'var(--tg-theme-secondary-bg-color, var(--tg-bg))',
          borderColor: chatList ? 'transparent' : isBloom ? BLOOM.border : 'var(--tg-theme-section-separator-color, rgba(142,142,147,0.3))',
        }}
        onClick={handleCardClick}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleTouchEnd}
        onTouchCancel={handleTouchEnd}
      >
        {isBloom ? bloomBody : (
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[16px] leading-snug text-tg-text">{formatMetaDateTime(t.date, t.start_time)}</p>
            {t.status === 'cancelled' ? (
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full border bg-red-100 text-red-700 border-red-300 dark:bg-red-400/20 dark:text-red-400 dark:border-red-400/30">
                {tr('Отменён')}
              </span>
            ) : t.status === 'active' ? (
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full border bg-yellow-100 text-yellow-800 border-yellow-300 dark:bg-yellow-400/20 dark:text-yellow-300 dark:border-yellow-300/30">
                {tr('Идёт')}
              </span>
            ) : t.status === 'completed' ? (
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full border bg-slate-200 text-slate-700 border-slate-300 dark:bg-white/10 dark:text-slate-300 dark:border-white/15">
                {tr('Завершён')}
              </span>
            ) : t.status !== 'draft' && (
              <p className={cn(
                'text-[13px] font-semibold',
                isParticipating ? 'text-tg-accent' : spotsLeft > 0 ? slotsTone(spotsLeft) : 'text-red-400',
              )}>
                {isParticipating ? tr('Участвую') : spotsLabel(spotsLeft)}
              </p>
            )}
          </div>

          <p className="text-tg-text font-extrabold text-base leading-tight">{t.title}</p>

          {t.venue_name && (
            <p className="text-[16px] leading-snug text-tg-muted w-full">
              <span className="truncate">{t.venue_name}</span>
            </p>
          )}

          <div className="flex items-center gap-3">
            <div className="text-[16px] leading-snug text-tg-muted inline-flex items-center min-w-0">
              <span className="truncate">{tr(FORMAT_LABELS[t.format] ?? t.format)}</span>
              <span className="text-[14px] leading-none opacity-80 mx-1">•</span>
              <span className="truncate">{t.min_level}/{t.max_level}</span>
              {priceLabel && (
                <>
                  <span className="text-[14px] leading-none opacity-80 mx-1">•</span>
                  <span className="truncate">{priceLabel}</span>
                </>
              )}
            </div>
          </div>
        </div>
        )}
      </div>
    </div>
  )
}
