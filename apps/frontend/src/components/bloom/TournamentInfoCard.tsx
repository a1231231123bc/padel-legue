import type { ReactNode } from 'react'
import { BarChart3, CalendarDays, CircleDot, Clock3, MapPin, Wallet } from 'lucide-react'

function Cell({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-center gap-2.5 text-[15px] text-[color:var(--bloom-text)] min-w-0">
      <span className="text-[color:var(--bloom-accent)] flex shrink-0">{icon}</span>
      <span className="min-w-0 truncate">{children}</span>
    </div>
  )
}

/** Canvas tournament info: outlined card, two columns, accent icons. */
export function BloomTournamentInfoCard({
  date,
  time,
  format,
  levels,
  venue,
  price,
  onVenueClick,
}: {
  date: string
  time: string
  format: string
  levels: string
  venue: string
  price: string
  onVenueClick?: () => void
}) {
  const ic = { className: 'h-[18px] w-[18px]', strokeWidth: 1.8 }
  return (
    <div className="mt-4 rounded-[14px] border border-[color:var(--bloom-border)] bg-[color:var(--bloom-card)] p-4">
      <div className="grid grid-cols-2 gap-x-2.5 gap-y-3">
        <Cell icon={<CalendarDays {...ic} />}>{date}</Cell>
        <Cell icon={<Clock3 {...ic} />}>{time}</Cell>
        <Cell icon={<CircleDot {...ic} />}>{format}</Cell>
        <Cell icon={<BarChart3 {...ic} />}>{levels}</Cell>
        <Cell icon={<MapPin {...ic} />}>
          {onVenueClick ? (
            <button type="button" onClick={onVenueClick} className="truncate text-left underline underline-offset-2 decoration-[color:var(--bloom-border)] active:opacity-70">
              {venue}
            </button>
          ) : venue}
        </Cell>
        <Cell icon={<Wallet {...ic} />}>{price}</Cell>
      </div>
    </div>
  )
}
