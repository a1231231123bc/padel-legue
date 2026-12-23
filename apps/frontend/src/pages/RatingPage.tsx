import { useState } from 'react'
import { createPortal } from 'react-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, TrendingDown, TrendingUp } from 'lucide-react'
import { adminApi, usersApi, type RatingEntry, type RatingLevel } from '@/lib/api'
import { Avatar } from '@/components/ui/Avatar'
import { cn } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { tr, getLang } from '@/i18n'

const LEVELS: RatingLevel[] = ['D-', 'D', 'D+', 'C-', 'C', 'C+', 'B']

/** Club table: which rating range is which level. */
const LEVEL_BANDS: Array<[RatingLevel, string]> = [
  ['D-', '1.50–1.99'],
  ['D', '2.00–2.49'],
  ['D+', '2.50–2.99'],
  ['C-', '3.00–3.49'],
  ['C', '3.50–3.99'],
  ['C+', '4.00–4.74'],
  ['B', '4.75+'],
]

const MEDAL_CLASSES: Record<number, string> = {
  1: 'bg-[#f5c542] text-[#3d2c00]',
  2: 'bg-[#c9d1d9] text-[#1f2933]',
  3: 'bg-[#d08a4e] text-[#2e1503]',
}

function formatRating(value: number): string {
  return value.toFixed(2)
}

function winRate(entry: RatingEntry): number {
  return entry.games_count > 0 ? Math.round((entry.wins_count / entry.games_count) * 100) : 0
}

function matchesLabel(n: number): string {
  const mod10 = n % 10
  const mod100 = n % 100
  if (getLang() === 'en') return `${n} ${n === 1 ? 'match' : 'matches'}`
  if (mod10 === 1 && mod100 !== 11) return `${n} матч`
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} матча`
  return `${n} матчей`
}

function Delta({ value, className }: { value: number; className?: string }) {
  if (Math.abs(value) < 0.005) return null
  const up = value > 0
  const Icon = up ? TrendingUp : TrendingDown
  return (
    <span
      className={cn(
        'inline-flex items-center gap-0.5 text-[11px] font-semibold tabular-nums',
        isBloom ? (up ? 'text-[color:var(--bloom-text)] text-[12px] font-bold' : 'text-[color:var(--bloom-faint)] text-[12px] font-bold') : up ? 'text-emerald-500' : 'text-red-500',
        className,
      )}
      title={tr('Изменение за 30 дней')}
    >
      <Icon className="h-3 w-3" strokeWidth={2.4} />
      {up ? '+' : '−'}
      {Math.abs(value).toFixed(2)}
    </span>
  )
}

function RankBadge({ rank, highlight }: { rank: number | null; highlight?: boolean }) {
  if (rank == null) {
    return <span className="w-7 text-center text-tg-muted text-sm font-bold">—</span>
  }
  if (isBloom) {
    if (highlight) {
      return <span className="w-[26px] h-[26px] shrink-0 rounded-full border-[1.5px] border-[color:var(--bloom-fill-border)] bg-[color:var(--bloom-fill)] text-[color:var(--bloom-on-accent)] flex items-center justify-center text-[14px] font-bold">{rank}</span>
    }
    if (rank <= 3) {
      return <span className="w-[26px] h-[26px] shrink-0 rounded-full border-[1.5px] border-[color:var(--bloom-accent)] text-[color:var(--bloom-accent)] flex items-center justify-center text-[14px] font-bold">{rank}</span>
    }
    return <span className="w-[26px] shrink-0 text-center text-[color:var(--bloom-muted)] text-[15px] font-semibold tabular-nums">{rank}</span>
  }
  const medal = MEDAL_CLASSES[rank]
  if (medal) {
    return (
      <span className={cn('w-7 h-7 rounded-full flex items-center justify-center text-xs font-extrabold', medal)}>
        {rank}
      </span>
    )
  }
  return <span className="w-7 text-center text-tg-muted text-sm font-bold tabular-nums">{rank}</span>
}

function PlayerRow({ entry, highlight, onEdit }: { entry: RatingEntry; highlight?: boolean; onEdit?: (entry: RatingEntry) => void }) {
  const name = [entry.first_name, entry.last_name].filter(Boolean).join(' ')
  return (
    <div
      role={onEdit ? 'button' : undefined}
      onClick={onEdit ? () => onEdit(entry) : undefined}
      className={cn(
        isBloom ? 'flex items-center gap-3 px-3.5 py-2.5 rounded-[14px] border' : 'flex items-center gap-3 px-3 py-2.5 rounded-tg',
        isBloom
          ? highlight ? 'bg-[color:var(--bloom-selected)] border-[color:var(--bloom-fill-border)]' : 'bg-[color:var(--bloom-card)] border-[color:var(--bloom-border)]'
          : highlight ? 'bg-tg-card border-2 border-tg-accent' : 'bg-tg-card border border-tg-border',
      )}
    >
      <RankBadge rank={entry.rank} highlight={highlight} />
      <Avatar firstName={entry.first_name} lastName={entry.last_name} photoUrl={entry.photo_url} className={isBloom ? '!w-10 !h-10' : undefined} />
      <div className="flex-1 min-w-0">
        <p className={isBloom ? 'text-tg-text font-semibold text-[16px] truncate' : 'text-tg-text font-bold text-sm truncate'}>
          {name}
          {highlight && <span className={isBloom ? 'text-[color:var(--bloom-accent-soft)] text-[13px]' : 'text-tg-accent font-semibold'}> · {tr('вы')}</span>}
        </p>
        <p className={isBloom ? 'text-tg-muted text-[12px] truncate mt-0.5' : 'text-tg-muted text-xs truncate'}>
          {entry.rating_level} · {matchesLabel(entry.games_count)}
          {entry.games_count > 0 && ` · ${tr('{n}% побед', { n: winRate(entry) })}`}
        </p>
      </div>
      <div className="flex flex-col items-end">
        <span className={isBloom ? 'text-tg-text font-semibold text-[20px] leading-tight tabular-nums' : 'text-tg-text font-extrabold text-lg leading-tight tabular-nums'}>
          {formatRating(entry.rating)}
        </span>
        <Delta value={entry.delta_30d} />
      </div>
    </div>
  )
}

function MyCard({ me, total }: { me: RatingEntry; total: number }) {
  return (
    <div className={isBloom ? 'mx-4 mb-4 mt-4' : 'mx-4 mb-4 rounded-tg p-px bg-[linear-gradient(135deg,var(--brand-accent-primary),var(--brand-accent-secondary))]'}>
      {isBloom && (
        <div className="relative z-[1] flex justify-center -mb-[14px]">
          <span className="bloom-pill">{tr('Мой сезон')}</span>
        </div>
      )}
      <div className={isBloom
        ? 'rounded-[14px] border border-[color:var(--bloom-border)] bg-[color:var(--bloom-card)] px-4 pt-6 pb-4 flex items-center'
        : 'bg-tg-bg rounded-[15px] p-4 flex items-center'}
      >
        <div className="flex-1 flex flex-col items-center gap-0.5">
          <span className={isBloom ? 'text-[color:var(--bloom-accent)] font-semibold text-[28px] leading-none tabular-nums' : 'text-tg-text font-extrabold text-[24px] leading-none tabular-nums'}>
            {formatRating(me.rating)}
          </span>
          <span className={isBloom ? 'text-tg-muted text-[12px] mt-1' : 'text-tg-muted text-xs font-semibold'}>{isBloom ? tr('мой рейтинг') : tr('Мой рейтинг')} · {me.rating_level}</span>
          <Delta value={me.delta_30d} />
        </div>
        <div className={isBloom ? 'w-px self-stretch my-1.5 bg-[color:var(--bloom-border)]' : 'w-px h-8 bg-[rgba(142,142,147,0.3)]'} />
        <div className="flex-1 flex flex-col items-center gap-0.5">
          <span className={isBloom ? 'text-tg-text font-semibold text-[28px] leading-none tabular-nums' : 'text-tg-text font-extrabold text-[24px] leading-none tabular-nums'}>
            {me.rank != null ? me.rank : '—'}
          </span>
          <span className={isBloom ? 'text-tg-muted text-[12px] mt-1' : 'text-tg-muted text-xs font-semibold'}>
            {me.rank != null ? tr('место из {total}', { total }) : tr('ещё нет матчей')}
          </span>
        </div>
        <div className={isBloom ? 'w-px self-stretch my-1.5 bg-[color:var(--bloom-border)]' : 'w-px h-8 bg-[rgba(142,142,147,0.3)]'} />
        <div className="flex-1 flex flex-col items-center gap-0.5">
          <span className={isBloom ? 'text-tg-text font-semibold text-[28px] leading-none tabular-nums' : 'text-tg-text font-extrabold text-[24px] leading-none tabular-nums'}>
            {winRate(me)}%
          </span>
          <span className={isBloom ? 'text-tg-muted text-[12px] mt-1' : 'text-tg-muted text-xs font-semibold'}>{tr('побед')}</span>
        </div>
      </div>
    </div>
  )
}

function HowItWorks() {
  const [open, setOpen] = useState(false)
  return (
    <div className="mx-4 mb-4 bg-tg-card border border-tg-border rounded-tg">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full flex items-center justify-between px-4 py-3 text-left"
      >
        <span className="text-tg-text font-bold text-sm">{tr('Как считается рейтинг')}</span>
        <ChevronDown className={cn('h-4 w-4 text-tg-muted transition-transform', open && 'rotate-180')} />
      </button>
      {open && (
        <div className="px-4 pb-4 text-tg-muted text-xs leading-relaxed space-y-2">
          <p>
            {tr('У каждого игрока одно число по шкале от 1.0 (новичок) до 7.0 (профи). Уровень определяется по рейтингу:')}
          </p>
          <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 tabular-nums">
            {LEVEL_BANDS.map(([lvl, range]) => (
              <div key={lvl} className="flex gap-3">
                <span className="w-7 text-tg-text font-semibold">{lvl}</span>
                <span>{range}</span>
              </div>
            ))}
          </div>
          <p>
            {tr('Уровень в профиле всегда совпадает с рейтингом и меняется сам после матчей. Если выбрать уровень вручную, рейтинг встанет в середину его диапазона.')}
          </p>
          <p>
            {tr('После каждого сыгранного матча рейтинг пересчитывается. Победа над сильной парой даёт больше, чем над слабой, а поражение от слабой пары стоит дороже. Уверенный счёт весит немного больше, чем победа на тай-брейках.')}
          </p>
          <p>
            {tr('Первые 10 матчей рейтинг меняется быстрее, чтобы быстрее найти ваш настоящий уровень. Технические победы (неявка соперника) рейтинг не меняют.')}
          </p>
        </div>
      )}
    </div>
  )
}

const LEVEL_FLOORS: Array<[number, RatingLevel]> = [
  [4.75, 'B'], [4.0, 'C+'], [3.5, 'C'], [3.0, 'C-'], [2.5, 'D+'], [2.0, 'D'],
]

const LEVEL_MIDDLE: Array<[RatingLevel, number]> = [
  ['D-', 1.75], ['D', 2.25], ['D+', 2.75], ['C-', 3.25], ['C', 3.75], ['C+', 4.35],
]

function levelForRating(value: number): RatingLevel {
  for (const [floor, lvl] of LEVEL_FLOORS) if (value >= floor - 1e-9) return lvl
  return 'D-'
}

function EditRatingDialog({ entry, onClose }: { entry: RatingEntry; onClose: () => void }) {
  const queryClient = useQueryClient()
  const [value, setValue] = useState(entry.rating.toFixed(2))
  const parsed = Number(value.replace(',', '.'))
  const valid = Number.isFinite(parsed) && parsed >= 1 && parsed <= 7
  const { mutate, isPending, isError } = useMutation({
    mutationFn: () => adminApi.setUserRating(entry.user_id, Math.round(parsed * 100) / 100),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['rating'] })
      queryClient.invalidateQueries({ queryKey: ['me'] })
      onClose()
    },
  })
  const name = [entry.first_name, entry.last_name].filter(Boolean).join(' ')
  return createPortal(
    <div className="fixed inset-0 z-[220] flex items-end justify-center bg-black/50" onClick={onClose}>
      <div
        className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
        <h3 className="text-tg-text font-extrabold text-lg mb-1">{tr('Рейтинг игрока')}</h3>
        <p className="text-tg-muted text-sm mb-4">{name}</p>
        <input
          type="text"
          inputMode="decimal"
          autoFocus
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className="w-full bg-tg-card border border-tg-border rounded-tg px-4 py-3 text-tg-text text-lg tabular-nums mb-2 outline-none focus:border-tg-accent/50 transition-colors"
        />
        <p className="text-tg-muted text-xs mb-4">
          {valid
            ? tr('Уровень станет {level}. Допустимо от 1.00 до 7.00.', { level: levelForRating(parsed) })
            : tr('Введите число от 1.00 до 7.00.')}
        </p>
        <p className="text-tg-muted text-xs mb-2">{tr('Или выберите уровень — рейтинг встанет в его середину:')}</p>
        <div className="flex flex-wrap gap-2 mb-4">
          {LEVEL_MIDDLE.map(([lvl, mid]) => (
            <button
              key={lvl}
              type="button"
              onClick={() => setValue(mid.toFixed(2))}
              className={cn(
                'px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors',
                valid && levelForRating(parsed) === lvl
                  ? 'bg-tg-accent text-tg-btn-text border-tg-accent'
                  : 'bg-tg-card text-tg-text border-tg-border',
              )}
            >
              {lvl}
            </button>
          ))}
        </div>
        {isError && <p className="text-red-500 text-xs mb-3">{tr('Не удалось сохранить')}</p>}
        <div className="flex gap-3">
          <button
            type="button"
            onClick={onClose}
            className="flex-1 bg-tg-card text-tg-text font-bold text-sm py-3 rounded-tg border border-tg-border active:opacity-70"
          >
            {tr('Отмена')}
          </button>
          <button
            type="button"
            onClick={() => mutate()}
            disabled={!valid || isPending}
            className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
          >
            {isPending ? tr('Сохранение...') : tr('Сохранить')}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  )
}

export function RatingPage() {
  const [level, setLevel] = useState<RatingLevel | undefined>(undefined)

  const { data, isLoading, isError } = useQuery({
    queryKey: ['rating', level ?? 'all'],
    queryFn: () => usersApi.rating({ level, limit: 200 }),
    staleTime: 60_000,
  })

  const { data: currentUser } = useQuery({ queryKey: ['me'], queryFn: usersApi.me, staleTime: 5 * 60_000 })
  const isAdmin = currentUser?.role === 'admin' || currentUser?.role === 'superadmin'
  const [editing, setEditing] = useState<RatingEntry | null>(null)
  const onEdit = isAdmin ? setEditing : undefined

  const me = data?.me ?? null
  const meInList = me != null && data?.players.some((p) => p.user_id === me.user_id)

  return (
    <div className="flex flex-col pb-6">
      <div className="px-4 pt-3 pb-3">
        <span className="ui-page-title">{tr('Рейтинг')}</span>
        <p className="text-tg-muted text-xs mt-1">{tr('Шкала 1.0–7.0 · обновляется после каждого матча')}</p>
      </div>

      {me && <MyCard me={me} total={data?.total ?? 0} />}

      <HowItWorks />

      {isAdmin && (
        <p className="px-4 mb-2 text-tg-muted text-xs">{tr('Нажмите на игрока, чтобы изменить его рейтинг.')}</p>
      )}

      <div className="px-4 mb-3 flex gap-2 overflow-x-auto">
        {[undefined, ...LEVELS].map((lvl) => (
          <button
            key={lvl ?? 'all'}
            type="button"
            onClick={() => setLevel(lvl)}
            className={cn(
              'shrink-0 px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors',
              level === lvl
                ? 'bg-tg-accent text-tg-btn-text border-tg-accent'
                : 'bg-tg-card text-tg-text border-tg-border',
            )}
          >
            {lvl ?? tr('Все')}
          </button>
        ))}
      </div>

      <div className="px-4 flex flex-col gap-2">
        {isLoading &&
          Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-[60px] rounded-tg bg-tg-card border border-tg-border animate-pulse" />
          ))}

        {isError && <p className="text-center text-tg-muted text-sm py-10">{tr('Не удалось загрузить рейтинг')}</p>}

        {data && data.players.length === 0 && (
          <div className="text-center py-12">
            <p className="text-tg-text font-bold mb-1">{tr('Пока пусто')}</p>
            <p className="text-tg-muted text-sm">
              {level ? tr('Нет игроков с уровнем {level}.', { level }) : tr('Здесь появятся все игроки клуба.')}
            </p>
          </div>
        )}

        {data?.players.map((p) => (
          <PlayerRow key={p.user_id} entry={p} highlight={p.user_id === me?.user_id} onEdit={onEdit} />
        ))}

        {me && me.rank != null && !meInList && (
          <>
            <div className="text-center text-tg-muted text-xs py-1">···</div>
            <PlayerRow entry={me} highlight onEdit={onEdit} />
          </>
        )}
      </div>
      {editing && <EditRatingDialog entry={editing} onClose={() => setEditing(null)} />}
    </div>
  )
}
