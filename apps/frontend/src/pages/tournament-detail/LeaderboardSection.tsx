/**
 * Tournament leaderboard — rank, player, points, wins/losses, set diff.
 *
 * Backend computes the table per-format (sum-of-games for Americano/Mexicano,
 * court value + half-points for King of Court, court value + wins for
 * Escalera, 3pts-per-win for round-robin / SE). The hint line tells the
 * viewer how the points column was calculated for the current format.
 */
import type { Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { FORMAT_POINTS_HINT } from './utils'
import { isBloom } from '@/lib/theme'
import { tr } from '@/i18n'

interface Props {
  tournament: Tournament
  myUserId: number | undefined
}

function playerLabel(u: { first_name: string; last_name?: string | null }): string {
  return `${u.first_name} ${u.last_name ?? ''}`.trim() || '—'
}

function formatPoints(p: number): string {
  // KoC half-points are e.g. 5.5; everything else integer. Render concisely.
  return Number.isInteger(p) ? String(p) : p.toFixed(1)
}

export function LeaderboardSection({ tournament, myUserId }: Props) {
  const all = tournament.leaderboard ?? []
  // Fixed pairs: partners always have the same result, one row and one place per pair.
  const byPairs = isBloom && tournament.format === 'round_robin'
  const seen = new Set<number>()
  const leaderboard = !byPairs ? all : all
    .filter((e) => {
      if (seen.has(e.user.id)) return false
      seen.add(e.user.id)
      if (e.partner) seen.add(e.partner.id)
      return true
    })
    .map((e, i) => ({ ...e, rank: i + 1 }))
  if (leaderboard.length === 0) {
    return (
      <p className="text-tg-muted text-sm text-center py-4">
        {tr('Таблица появится после первого сыгранного матча.')}
      </p>
    )
  }

  const hint = FORMAT_POINTS_HINT[tournament.format]

  return (
    <div className="flex flex-col gap-3">
      {hint && <p className="text-tg-muted text-xs">{tr(hint)}</p>}

      <div className="rounded-tg border border-tg-border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-tg-card text-tg-muted text-xs">
            <tr>
              <th className="px-3 py-2 text-left w-8">#</th>
              <th className="px-3 py-2 text-left">{byPairs ? tr('Пара') : tr('Игрок')}</th>
              <th className="px-2 py-2 text-right">{tr('Очки')}</th>
              <th className="px-2 py-2 text-right">{tr('В/П')}</th>
              <th className="px-2 py-2 text-right hidden sm:table-cell">Δ</th>
            </tr>
          </thead>
          <tbody>
            {leaderboard.map((e, i) => {
              const isMe = myUserId != null && (e.user.id === myUserId || (byPairs && e.partner?.id === myUserId))
              const isLast = i === leaderboard.length - 1
              return (
                <tr
                  key={e.user.id}
                  className={cn(
                    !isLast && 'border-b border-tg-border',
                    isMe && 'bg-[color:var(--brand-accent-primary,#14B875)]/10',
                  )}
                >
                  <td className="px-3 py-2 text-tg-muted">{e.rank}</td>
                  <td className="px-3 py-2 text-tg-text">
                    <span className={cn(isMe && 'font-semibold')}>
                      {playerLabel(e.user)}
                    </span>
                    <span className="text-tg-muted text-xs ml-1.5">{e.user.level}</span>
                    {byPairs && e.partner && (
                      <p className={cn(isMe && 'font-semibold')}>
                        {playerLabel(e.partner)}
                        <span className="text-tg-muted text-xs ml-1.5">{e.partner.level}</span>
                      </p>
                    )}
                    {!byPairs && e.partner && (
                      <p className="text-tg-muted text-xs">
                        {tr('в паре с')} {playerLabel(e.partner)}
                      </p>
                    )}
                  </td>
                  <td className="px-2 py-2 text-tg-text text-right font-mono font-semibold">
                    {formatPoints(e.points)}
                  </td>
                  <td className="px-2 py-2 text-tg-muted text-right text-xs">
                    {e.wins}/{e.losses}
                  </td>
                  <td className="px-2 py-2 text-tg-muted text-right text-xs hidden sm:table-cell">
                    {e.set_diff > 0 ? `+${e.set_diff}` : e.set_diff}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
