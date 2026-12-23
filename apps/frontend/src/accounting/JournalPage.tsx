import { useState } from 'react'
import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { acc, day } from './api'
import type { JournalArea, JournalFilters } from './api'
import { ExportButton } from './ExportButton'
import { Button, Card, Check, Chips, Field, Loading } from './ui'

const AREAS: [JournalArea, string][] = [
  ['all', 'Всё'],
  ['money', 'Оплаты'],
  ['signups', 'Записи'],
  ['games', 'Игры'],
  ['bot', 'Бот'],
  ['refusals', 'Не вышло'],
]

/** Everything that happened: payments, sign-ups, games, the bot. Read only. */
export function JournalPage() {
  const [filters, setFilters] = useState<JournalFilters>({ area: 'all' })
  const [service, setService] = useState(false)
  const set = (change: Partial<JournalFilters>) => setFilters((f) => ({ ...f, ...change }))
  const games = useQuery({ queryKey: ['acc', 'tournaments'], queryFn: acc.tournaments })
  const people = useQuery({ queryKey: ['acc', 'balances'], queryFn: acc.balances })
  const query = useInfiniteQuery({
    queryKey: ['acc', 'journal', filters, service],
    queryFn: ({ pageParam }) => acc.journal(filters, service, pageParam),
    initialPageParam: null as number | null,
    getNextPageParam: (page) => page.next,
  })
  const rows = query.data?.pages.flatMap((p) => p.rows) ?? []
  const players = [...(people.data?.players ?? [])].sort((a, b) => a.name.localeCompare(b.name, 'ru'))

  return (
    <>
      <header className="acc-head">
        <h1>Журнал</h1>
        <div className="acc-actions">
          <ExportButton load={() => acc.exportJournal(filters)} name="bloom-journal.csv" />
        </div>
      </header>
      <Card>
        <Chips label="Что показать" value={filters.area} options={AREAS} onChange={(area) => set({ area })} />
        <div className="acc-fields">
          <Select label="Игра" value={filters.tournament_id} onChange={(id) => set({ tournament_id: id })}
            options={(games.data ?? []).map((t) => [t.id, `${day(t.date)} ${t.title}`])} />
          <Select label="Игрок" value={filters.user_id} onChange={(id) => set({ user_id: id })}
            options={players.map((p) => [p.id, p.name])} />
          <Field label="С даты" type="date" value={filters.date_from ?? ''}
            onChange={(e) => set({ date_from: e.target.value || undefined })} />
          <Field label="По дату" type="date" value={filters.date_to ?? ''}
            onChange={(e) => set({ date_to: e.target.value || undefined })} />
        </div>
        <Check label="Показать служебные записи" checked={service} onChange={setService} />
      </Card>
      {!query.data ? <Loading error={query.error} retry={() => void query.refetch()} /> : (
        <Card>
          {rows.length ? (
            <ul className="acc-list acc-journal">
              {rows.map((r) => (
                <li key={r.id}>
                  <time dateTime={r.at}>{when(r.at)}</time>
                  <span className="acc-list-text">
                    <b className={clsx(r.refused && 'acc-warn')}>{r.title}</b>
                    {r.details && <small className="acc-journal-details">{r.details}</small>}
                    <small>
                      {[
                        r.player && `Игрок: ${r.player}`,
                        r.tournament && `Игра: ${r.tournament}`,
                        ['Автоматически', 'Сервер', 'Бот'].includes(r.who) ? r.who : `${r.who}, ${r.source}`,
                      ].filter(Boolean).join(' · ')}
                    </small>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="acc-muted">{query.hasNextPage ? 'Здесь ничего нет, посмотрите раньше.' : 'Таких записей нет.'}</p>
          )}
          {query.hasNextPage && (
            <Button disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Показать ещё</Button>
          )}
        </Card>
      )}
    </>
  )
}

/** The club's local time, wherever the admin is. */
const when = (iso: string) =>
  new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', timeZone: 'Asia/Dubai',
  })

function Select({ label, value, options, onChange }: {
  label: string
  value: number | undefined
  options: [number, string][]
  onChange: (value: number | undefined) => void
}) {
  return (
    <label className="acc-field">
      <span className="acc-small acc-muted">{label}</span>
      <select value={value ?? ''} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}>
        <option value="">Все</option>
        {options.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
      </select>
    </label>
  )
}
