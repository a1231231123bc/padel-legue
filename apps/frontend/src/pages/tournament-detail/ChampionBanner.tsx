/**
 * Champion banner — shown when a bracket-style tournament has a winner.
 * Sits at the top of the Tournament Detail page after status row.
 */
import { Trophy } from 'lucide-react'
import { Avatar } from '@/components/ui/Avatar'
import type { Tournament, UserSnippet } from '@/lib/api'
import { tr } from '@/i18n'

interface Props {
  tournament: Tournament
}

export function ChampionBanner({ tournament }: Props) {
  const ids = tournament.champion_user_ids
  if (!ids || ids.length === 0) return null

  // Resolve names from participants list (we have UserSnippet there).
  const champions: UserSnippet[] = ids
    .map((id) => {
      const p = (tournament.participants ?? []).find((x) => x.user.id === id)
      return p?.user
    })
    .filter((u): u is UserSnippet => Boolean(u))

  if (champions.length === 0) return null

  return (
    <div className="mt-4 rounded-tg border border-amber-400/40 bg-gradient-to-r from-amber-400/10 to-amber-500/5 p-4">
      <div className="flex items-center gap-2 mb-3">
        <Trophy className="h-5 w-5 text-amber-400" strokeWidth={2.5} />
        <h3 className="text-amber-400 font-bold text-sm uppercase tracking-wide">
          {champions.length > 1 ? tr('Чемпионы') : tr('Чемпион')}
        </h3>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {champions.map((u) => (
          <div key={u.id} className="inline-flex items-center gap-2">
            <Avatar firstName={u.first_name} lastName={u.last_name} size="md" />
            <div>
              <p className="text-tg-text font-semibold text-sm">
                {u.first_name} {u.last_name ?? ''}
              </p>
              <p className="text-tg-muted text-xs">{u.level}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
