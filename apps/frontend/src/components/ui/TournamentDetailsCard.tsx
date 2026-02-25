import { CalendarDays, Link2, MapPin } from 'lucide-react'

type TournamentDetailsCardProps = {
  title: string
  dateLabel: string
  location?: string | null
  format: string
  onShare: () => void
}

export function TournamentDetailsCard({
  title,
  dateLabel,
  location,
  format,
  onShare,
}: TournamentDetailsCardProps) {
  return (
    <article className="w-full rounded-tg bg-tg-card border border-tg-border p-4 sm:p-5 shadow-none">
      <header className="mb-4">
        <h2 className="text-tg-text text-lg sm:text-xl font-extrabold leading-tight">{title}</h2>
        <p className="mt-2 inline-flex items-center gap-1.5 text-tg-muted text-sm sm:text-base">
          <CalendarDays className="h-4 w-4" strokeWidth={2} />
          {dateLabel}
        </p>
      </header>

      <div className="mb-5 flex flex-wrap items-center gap-2.5">
        <span className="inline-flex items-center rounded-tg-sm bg-tg-secondary border border-tg-border px-3 py-1.5 text-sm text-tg-muted">
          {format}
        </span>
        {location && (
          <span className="inline-flex items-center gap-1.5 rounded-tg-sm bg-tg-secondary border border-tg-border px-3 py-1.5 text-sm text-tg-muted">
            <MapPin className="h-3.5 w-3.5" strokeWidth={2} />
            {location}
          </span>
        )}
      </div>

      <button
        type="button"
        onClick={onShare}
        className="w-full sm:w-auto rounded-tg-sm border border-tg-border bg-tg-accent px-4 py-2.5 text-sm font-bold text-tg-btn-text transition-opacity hover:opacity-95 active:opacity-90 shadow-none inline-flex items-center justify-center gap-2"
      >
        <Link2 className="h-4 w-4" strokeWidth={2} />
        Share
      </button>
    </article>
  )
}
