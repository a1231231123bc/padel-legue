import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { acc, day, plural } from './api'
import type { Stats, StatsDay, StatsGame } from './api'
import { Button, Card, Chips, Kpi, Loading, Progress } from './ui'

type Period = 'week' | 'month' | 'all'

const PERIOD_NOTE: Record<Period, string> = {
  week: 'за 7 дней',
  month: 'за 30 дней',
  all: 'за всё время',
}

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

export function StatsPage({ today }: { today: string }) {
  const [period, setPeriod] = useState<Period>('month')
  const from = period === 'all' ? null : addDays(today, period === 'week' ? -6 : -29)
  const query = useQuery({
    queryKey: ['acc', 'stats', from],
    queryFn: () => acc.stats(from),
    refetchInterval: 60_000,
    placeholderData: keepPreviousData, // the numbers stay put while the period changes
  })
  return (
    <>
      <header className="acc-head"><h1>Статистика</h1></header>
      {query.data && <People data={query.data} />}
      <Chips
        label="Период"
        value={period}
        options={[['week', '7 дней'], ['month', '30 дней'], ['all', 'Всё время']]}
        onChange={setPeriod}
      />
      {query.data
        ? <Content data={query.data} note={PERIOD_NOTE[period]} today={today} />
        : <Loading error={query.error} retry={() => void query.refetch()} />}
    </>
  )
}

const percent = (part: number, whole: number) => (whole > 0 ? Math.round((part / whole) * 100) : 0)

function filled(games: StatsGame[]) {
  const taken = games.reduce((sum, g) => sum + g.players, 0)
  const places = games.reduce((sum, g) => sum + g.max_players, 0)
  return { taken, places, percent: percent(taken, places) }
}

function People({ data }: { data: Stats }) {
  const p = data.players
  const added = p.total - p.came
  return (
    <div className="acc-kpis">
      <Kpi
        hero
        label="Людей в боте"
        value={p.came}
        note={added
          ? `Сами открыли бота или приложение. Ещё ${added} добавили организаторы, всего в базе ${p.total}`
          : 'Все сами открыли бота или приложение'}
      />
      <Kpi label="Новых сегодня" value={p.new_today} />
      <Kpi label="Новых за 7 дней" value={p.new_week} />
      <Kpi label="Новых за 30 дней" value={p.new_month} />
    </div>
  )
}

function Content({ data, note, today }: { data: Stats; note: string; today: string }) {
  const { players: p, events: e, messages: m } = data
  const open = data.games.filter((g) => g.status === 'registration' && g.date >= today)
  const held = data.games.filter((g) => !open.includes(g))
  const main = filled(open.length ? open : held)
  const step = { 1: 'по дням', 7: 'по неделям', 30: 'по месяцам' }[bucketSize(data.days.length)]

  return (
    <>
      <div className="acc-kpis acc-kpis-4">
        <Kpi label={`Записи ${note}`} value={e.joined} note={e.waitlisted ? `Ещё в лист ожидания ${e.waitlisted}` : undefined} />
        <Kpi
          label={`Отказы ${note}`}
          value={e.left}
          note={[
            e.left_late && `Меньше чем за сутки ${e.left_late}`,
            e.removed && `Убрали организаторы ${e.removed}`,
          ].filter(Boolean).join('. ') || undefined}
        />
        <Kpi
          label={open.length ? 'Заполнены ближайшие игры' : 'Заполняемость игр'}
          value={main.places ? `${main.percent}%` : '—'}
          note={main.places ? `Занято ${main.taken} из ${plural(main.places, 'места', 'мест', 'мест')}` : 'Игр за этот период нет'}
        />
        <Kpi label="В боте, но без игр" value={p.came_without_game} note="Ещё ни разу не записались" />
      </div>

      <div className="acc-cols acc-cols-even">
        <Card title={`Новые игроки ${step}`}>
          <DayChart days={data.days} series={[['new', 'Новые', 'acc-in']]} empty="Новых игроков за этот период не было." />
        </Card>
        <Card
          title={`Записи и отказы ${step}`}
          aside={
            <span className="acc-legend">
              <span><i className="acc-in" />Записи</span>
              <span><i className="acc-out" />Отказы</span>
            </span>
          }
        >
          <DayChart
            days={data.days}
            series={[['joined', 'Записи', 'acc-in'], ['left', 'Отказы', 'acc-out']]}
            empty="Записей и отказов за этот период не было."
          />
        </Card>
      </div>

      <Card title="Игры"><GamesTable games={data.games} today={today} /></Card>

      <div className="acc-cols acc-cols-even">
        <Card title="Путь игрока">
          <Bars
            max={p.total}
            rows={[
              ['Есть в базе', p.total],
              ['Сами зашли в бота или приложение', p.came],
              ['Записаны хотя бы на одну игру', p.signed_up],
              ['Сыграли', p.played],
              ['Сыграли два раза и больше', p.returned],
            ]}
          />
          <p className="acc-muted acc-small">За всё время. Записать на игру может и организатор, поэтому записанных бывает больше, чем зашедших.</p>
        </Card>
        <Card title="Уровни игроков">
          <Bars max={Math.max(...p.levels.map((l) => l.count))} rows={p.levels.map((l) => [l.level, l.count])} />
          <p className="acc-muted acc-small">
            Женщин {p.women}, мужчин {p.men}
            {p.total > p.women + p.men && `, пол не указан у ${p.total - p.women - p.men}`}.
          </p>
        </Card>
      </div>

      <div className="acc-cols acc-cols-even">
        <Card title="Кому бот может писать">
          <div className="acc-big"><b>{p.can_write}</b><span className="acc-muted">из {plural(p.total, 'игрока', 'игроков', 'игроков')}</span></div>
          <Progress value={p.can_write} max={p.total} />
          <p className="acc-muted acc-small">Считаем по последнему личному сообщению: дошло оно или Telegram отказал.</p>
          <Unreachable data={data} />
        </Card>
        <div className="acc-stack">
          <Card title={`Личные сообщения бота ${note}`}>
            <dl className="acc-facts">
              <div><dt>Дошли</dt><dd>{m.sent}</dd></div>
              <div><dt>Не дошли: игрок не запускал бота или заблокировал его</dt><dd>{m.unreachable}</dd></div>
              <div><dt>Не дошли из-за сбоя</dt><dd className={clsx(m.failed > 0 && 'acc-warn')}>{m.failed}</dd></div>
              {m.waiting > 0 && <div><dt>Ждут отправки</dt><dd>{m.waiting}</dd></div>}
            </dl>
          </Card>
          <Card title="Чаще всех играют">
            {p.top.length ? (
              <Bars max={p.top[0].games} rows={p.top.map((t) => [t.name, t.games])} />
            ) : <p className="acc-muted">Список появится после первой сыгранной игры.</p>}
          </Card>
        </div>
      </div>
    </>
  )
}

function Bars({ rows, max }: { rows: [string, number][]; max: number }) {
  return (
    <ul className="acc-bars acc-bars-stats">
      {rows.map(([name, n], i) => (
        <li key={`${i}${name}`}>
          <span>{name}</span>
          <b>{n}</b>
          <i>{n > 0 && <span style={{ width: `${(n / Math.max(max, 1)) * 100}%` }} />}</i>
        </li>
      ))}
    </ul>
  )
}

// ── Chart by days ────────────────────────────────────────────────────────────

type Key = 'new' | 'joined' | 'left'
interface Bucket { from: string; to: string; new: number; joined: number; left: number }

/** Days while they fit, then weeks, then 30-day steps. */
const bucketSize = (days: number) => (days <= 31 ? 1 : days <= 217 ? 7 : 30)

/** The last one ends today. */
function buckets(days: StatsDay[]): Bucket[] {
  const size = bucketSize(days.length)
  const out: Bucket[] = []
  for (let end = days.length; end > 0; end -= size) {
    const part = days.slice(Math.max(0, end - size), end)
    const sum = (key: Key) => part.reduce((total, d) => total + d[key], 0)
    out.unshift({ from: part[0].date, to: part[part.length - 1].date, new: sum('new'), joined: sum('joined'), left: sum('left') })
  }
  return out
}

function DayChart({ days, series, empty }: {
  days: StatsDay[]
  series: [Key, string, string][]
  empty: string
}) {
  const [active, setActive] = useState<number | null>(null)
  const rows = buckets(days)
  const peak = Math.max(...rows.flatMap((r) => series.map(([key]) => r[key])))
  if (!peak) return <p className="acc-muted">{empty}</p>

  // Whole people only, so the grid never has fractions.
  const power = 10 ** Math.floor(Math.log10(Math.max(peak / 4, 1)))
  const step = [1, 2, 5, 10].map((k) => k * power).find((s) => s * 4 >= peak) ?? peak
  const top = step * Math.ceil(peak / step)
  const lines = Array.from({ length: top / step + 1 }, (_, i) => i * step)
  const every = Math.ceil(rows.length / 6)
  const label = (r: Bucket) => (r.from === r.to ? day(r.from) : `${day(r.from)}–${day(r.to)}`)
  const values = (r: Bucket) => series.map(([key, name]) => `${name.toLowerCase()} ${r[key]}`).join(', ')
  const shown = active === null ? undefined : rows[active]

  return (
    <div>
      <p className="acc-muted acc-small" aria-live="polite">
        {shown ? <><b>{label(shown)}</b>: {values(shown)}</> : 'Наведите или нажмите на столбик, чтобы увидеть числа.'}
      </p>
      <div className="acc-chart acc-days" onMouseLeave={() => setActive(null)}>
        <div className="acc-grid" aria-hidden="true">
          {lines.map((v) => <span key={v} style={{ bottom: `${(v / top) * 100}%` }}>{v}</span>)}
        </div>
        {rows.map((r, i) => (
          <button
            key={r.from}
            type="button"
            className={clsx(i === active && 'active')}
            aria-label={`${label(r)}: ${values(r)}`}
            onMouseEnter={() => setActive(i)}
            onFocus={() => setActive(i)}
            onClick={() => setActive(i)}
          >
            <span className="acc-pair">
              {series.map(([key, , color]) => (
                <i key={key} className={color} style={{ height: `${(r[key] / top) * 100}%` }} />
              ))}
            </span>
            <small>{(rows.length - 1 - i) % every === 0 && day(r.to)}</small>
          </button>
        ))}
      </div>
    </div>
  )
}

// ── Tables ───────────────────────────────────────────────────────────────────

function gameNote(g: StatsGame, today: string): string {
  if (g.status === 'completed') return 'прошла'
  if (g.status === 'active') return 'идёт'
  return g.date >= today ? 'идёт запись' : 'не запущена'
}

function GamesTable({ games, today }: { games: StatsGame[]; today: string }) {
  const navigate = useNavigate()
  if (!games.length) return <p className="acc-muted">За этот период открытых игр нет. Черновики сюда не входят.</p>
  return (
    <table className="acc-table acc-table-wide">
      <thead>
        <tr>
          <th scope="col">Игра</th><th scope="col">Дата</th><th scope="col">Заполнена</th>
          <th scope="col" className="n">В ожидании</th><th scope="col" className="n">Отказались</th>
          <th scope="col" className="n">Убрали</th><th scope="col">Статус</th>
        </tr>
      </thead>
      <tbody>
        {games.map((g) => (
          <tr key={g.id} className="acc-click" onClick={() => navigate(`/accounting/t/${g.id}`)}>
            <th scope="row"><Link to={`/accounting/t/${g.id}`}>{g.title}</Link></th>
            <td data-label="Дата">{day(g.date)}</td>
            <td data-label="Заполнена">
              <span className="acc-fill">
                <Progress value={g.players} max={g.max_players} />
                {g.players} из {g.max_players}
              </span>
            </td>
            <td data-label="В ожидании" className="n">{g.waitlist}</td>
            <td data-label="Отказались" className="n">{g.left}</td>
            <td data-label="Убрали" className="n">{g.removed}</td>
            <td data-label="Статус">{gameNote(g, today)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

const REASONS = {
  never_came: 'Бот и приложение ещё ни разу не открыты',
  bot_closed: 'Бот не запущен или заблокирован',
  no_telegram: 'Нет привязки к Telegram',
}

function Unreachable({ data }: { data: Stats }) {
  const [open, setOpen] = useState(false)
  const rows = data.players.unreachable
  if (!rows.length) return <p className="acc-muted">Недоступных игроков нет.</p>
  const reasons = Object.keys(REASONS) as (keyof typeof REASONS)[]
  return (
    <>
      <h2>Не получат сообщения: {rows.length}</h2>
      <dl className="acc-facts">
        {reasons.map((key) => (
          <div key={key}><dt>{REASONS[key]}</dt><dd>{rows.filter((r) => r.reason === key).length}</dd></div>
        ))}
      </dl>
      {open && (
        <ul className="acc-list">
          {rows.map((r) => (
            <li key={r.id}>
              <span className="acc-list-text">
                <b>{r.name}</b>
                <small>{r.username && `@${r.username}, `}{REASONS[r.reason].toLowerCase()}</small>
              </span>
              {r.waiting_for_game && <small>есть в ближайшей игре</small>}
            </li>
          ))}
        </ul>
      )}
      <Button onClick={() => setOpen(!open)}>{open ? 'Скрыть имена' : 'Показать имена'}</Button>
    </>
  )
}
