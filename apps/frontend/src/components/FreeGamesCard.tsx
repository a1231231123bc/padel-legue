import { Gift } from 'lucide-react'
import { useFreeGames } from '@/lib/freeGames'
import { locale, tr } from '@/i18n'

/** Free games an admin gave to the player, in the profile. */
export function FreeGamesCard() {
  const data = useFreeGames()
  if (!data?.grants.length) return null
  const total = data.grants.reduce((sum, g) => sum + g.left, 0)
  const term = (day: string | null) => day
    ? tr('{n} до {day}', { day: new Date(`${day}T12:00:00`).toLocaleDateString(locale(), { day: 'numeric', month: 'long' }) })
    : tr('{n} без срока')
  return (
    <div className="mx-4 mb-4 p-4 bg-tg-card border border-tg-border rounded-tg flex items-center gap-3">
      <span className="w-10 h-10 shrink-0 rounded-full bg-tg-accent/15 flex items-center justify-center">
        <Gift className="h-5 w-5 text-tg-accent" strokeWidth={2} />
      </span>
      <div className="flex-1 min-w-0">
        <p className="text-tg-muted text-xs font-semibold">{tr('Бесплатные игры')}</p>
        <p className="text-tg-text font-extrabold text-lg leading-tight">{total}</p>
        <p className="text-tg-muted text-xs">
          {data.grants.map((g) => term(g.valid_until).replace('{n}', String(g.left))).join(', ')}
        </p>
      </div>
    </div>
  )
}
