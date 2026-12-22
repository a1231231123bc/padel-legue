/**
 * Horizontally-scrolling Hall of Fame ribbon — last few tournament champions.
 * Lives at the bottom of /tournaments. Quietly hides itself if there are
 * no champions yet.
 */
import { useQuery } from '@tanstack/react-query'
import { Trophy } from 'lucide-react'
import { Link } from 'react-router-dom'
import { tournamentsApi } from '@/lib/api'
import { tr } from '@/i18n'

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

export function ChampionsRibbon({ limit = 10 }: { limit?: number }) {
  const { data, isLoading } = useQuery({
    queryKey: ['tournament-champions', limit],
    queryFn: () => tournamentsApi.champions(limit),
    staleTime: 60_000,
  })

  if (isLoading || !data || data.length === 0) return null

  return (
    <section className="px-4 mt-6 mb-4">
      <div className="flex items-center gap-2 mb-3">
        <Trophy className="h-4 w-4 text-amber-400" strokeWidth={2.5} />
        <h2 className="text-tg-text font-semibold text-sm uppercase tracking-wide">
          {tr('Зал славы')}
        </h2>
      </div>
      <div className="flex gap-3 overflow-x-auto pb-2 -mx-4 px-4 snap-x snap-mandatory">
        {data.map((entry) => (
          <Link
            key={entry.tournament_id}
            to={`/tournaments/${entry.tournament_id}`}
            className="snap-start min-w-[200px] max-w-[240px] rounded-tg border border-amber-400/30 bg-gradient-to-br from-amber-400/8 to-amber-500/3 p-3 active:opacity-70"
          >
            <p className="text-tg-text font-semibold text-sm mb-1 line-clamp-1">
              {entry.title}
            </p>
            <p className="text-tg-muted text-[11px] mb-2">
              {tr(FORMAT_LABELS[entry.format] ?? entry.format)} · {entry.date}
            </p>
            <div className="flex flex-col gap-1">
              {entry.champions.map((c) => (
                <p key={c.id} className="text-amber-400 text-xs font-medium truncate">
                  🏆 {c.first_name} {c.last_name ?? ''}
                </p>
              ))}
            </div>
          </Link>
        ))}
      </div>
    </section>
  )
}
