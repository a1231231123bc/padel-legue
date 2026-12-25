import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight, Clock } from 'lucide-react'
import clsx from 'clsx'
import { acc, addDays, aed, day, money, monday, plural, statusNote } from './api'
import type { Overview, TournamentRow } from './api'
import { EntryDialog } from './EntryDialog'
import { NewGameDialog } from './NewGameDialog'
import { ExportButton } from './ExportButton'
import { Button, Card, CategoryBars, Chips, Kpi, Loading, Progress } from './ui'

type Period = 'week' | 'quarter' | 'year' | 'all'

function periodStart(period: Exclude<Period, 'week'>, today: string): string | null {
  if (period === 'all') return null
  if (period === 'year') return `${today.slice(0, 4)}-01-01`
  // Three calendar months including the current one.
  const d = new Date(Date.UTC(Number(today.slice(0, 4)), Number(today.slice(5, 7)) - 3, 1))
  return d.toISOString().slice(0, 10)
}

export function OverviewPage({ today }: { today: string }) {
  const [period, setPeriod] = useState<Period>('quarter')
  const [weeksBack, setWeeksBack] = useState(0)
  const [adding, setAdding] = useState<'income' | 'expense' | null>(null)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState(0)
  const navigate = useNavigate()
  const week = period === 'week'
  const from = week ? addDays(monday(today), -7 * weeksBack) : periodStart(period, today)
  const to = week && from ? addDays(from, 6) : null
  const query = useQuery({ queryKey: ['acc', 'overview', from, to], queryFn: () => acc.overview(from, to) })
  const data = query.data

  return (
    <>
      <header className="acc-head">
        <h1>Обзор</h1>
        <div className="acc-actions">
          <ExportButton />
          <Button onClick={() => setCreating(true)}>Создать игру</Button>
          <Button onClick={() => setAdding('income')}>Добавить доход</Button>
          <Button variant="primary" onClick={() => setAdding('expense')}>Добавить расход</Button>
        </div>
      </header>
      <Chips
        label="Период"
        value={period}
        options={[['week', 'Неделя'], ['quarter', '3 месяца'], ['year', 'Этот год'], ['all', 'Всё время']]}
        onChange={(next) => {
          setPeriod(next)
          setWeeksBack(0)
        }}
      />
      {from && to && (
        <div className="acc-week" role="group" aria-label="Выбор недели">
          <button type="button" aria-label="Предыдущая неделя" onClick={() => setWeeksBack(weeksBack + 1)}>
            <ChevronLeft size={20} aria-hidden />
          </button>
          <span aria-live="polite">
            <b>{day(from)}–{day(to, true)}</b>
            <small>{weeksBack === 0 ? 'эта неделя' : weeksBack === 1 ? 'прошлая неделя' : `${plural(weeksBack, 'неделю', 'недели', 'недель')} назад`}</small>
          </span>
          <button type="button" aria-label="Следующая неделя" disabled={weeksBack === 0} onClick={() => setWeeksBack(weeksBack - 1)}>
            <ChevronRight size={20} aria-hidden />
          </button>
        </div>
      )}
      {created > 0 && (
        <p className="acc-note" role="status">
          Создали {plural(created, 'игру', 'игры', 'игр')}. {week ? 'Они в приложении, а здесь появятся в неделе, на которую назначены.' : 'Они в списке «Все турниры» и в приложении.'}
        </p>
      )}
      {data ? <Content data={data} week={week} /> : <Loading error={query.error} retry={() => void query.refetch()} />}
      {adding && <EntryDialog kind={adding} today={today} onClose={() => setAdding(null)} />}
      {creating && (
        <NewGameDialog
          today={today}
          onClose={() => setCreating(false)}
          onCreated={(ids) => {
            setCreating(false)
            if (ids.length === 1) navigate(`/accounting/t/${ids[0]}`)
            else setCreated(ids.length)
          }}
        />
      )}
    </>
  )
}

function Content({ data, week }: { data: Overview; week: boolean }) {
  const held = data.tournaments.filter((t) => t.started || t.income || t.expenses)
  // Newest first, so the nearest one is the last of those that have not begun.
  const next = data.tournaments.filter((t) => t.status === 'registration' && !t.started).pop()
  return (
    <>
      <div className="acc-kpis">
        <Kpi
          hero
          label="Прибыль за период"
          value={aed(data.profit)}
          note={
            data.income > 0 && data.profit >= 0
              ? `С каждых 100 AED дохода остаётся ${Math.round((data.profit / data.income) * 100)} AED`
              : data.profit < 0 ? 'Расходы больше доходов' : 'Доходов и расходов пока нет'
          }
        />
        <Kpi label="Доходы" value={aed(data.income)} note={`Взносы ${money(data.fees)}, другое ${money(data.other_income)}`} />
        <Kpi
          label="Расходы"
          value={aed(data.expenses)}
          note={data.general_expenses ? `Из них ${money(data.general_expenses)} без турнира` : undefined}
        />
        <Kpi label="Сейчас в общей кассе" value={aed(data.cash)} note={data.debt ? `Ещё ждём взносов на ${money(data.debt)}` : week ? 'За эту неделю все взносы собраны' : 'Все взносы собраны'} />
      </div>
      <div className="acc-cols">
        <Card
          title="Доходы и расходы по турнирам"
          aside={
            <span className="acc-legend">
              <span><i className="acc-in" />Доходы</span>
              <span><i className="acc-out" />Расходы</span>
            </span>
          }
        >
          {held.length ? <Chart rows={held.slice(0, 6).reverse()} /> : (
            <p className="acc-muted">Здесь появятся турниры, когда пройдёт первый или вы запишете расход.</p>
          )}
        </Card>
        <Card title="Нужно сделать">
          <Todo data={data} week={week} />
          {next && (
            <div className="acc-next">
              <h2>Следующий турнир</h2>
              <Link to={`/accounting/t/${next.id}`}><b>{next.title}</b><span>{day(next.date)}</span></Link>
              <Progress value={next.players} max={next.max_players} />
              <small className="acc-muted">
                Записались {next.players} из {next.max_players}.
                {next.price > 0 && ` При полном составе взносов будет ${aed(next.price * next.max_players)}.`}
              </small>
            </div>
          )}
        </Card>
      </div>
      <div className="acc-cols">
        <Card title="Все турниры"><TournamentTable rows={data.tournaments} /></Card>
        <Card title="На что уходят деньги"><CategoryBars data={data.by_category} /></Card>
      </div>
    </>
  )
}

function Todo({ data, week }: { data: Overview; week: boolean }) {
  const items: { key: string; to: string; title: string; note: string }[] = []
  for (const t of data.tournaments) {
    if (t.debt) {
      items.push({
        key: `d${t.id}`, to: `/accounting/t/${t.id}/fees`,
        title: `Собрать взносы: ${aed(t.debt)}`, note: `${t.title}, ${plural(t.debtors, 'игрок не сдал', 'игрока не сдали', 'игроков не сдали')}`,
      })
    } else if (t.status === 'completed' && !t.closed_at && !t.unpaid && !t.income_pending) {
      items.push({ key: `c${t.id}`, to: `/accounting/t/${t.id}/result`, title: `Закрыть «${t.title}»`, note: 'Всё собрано и оплачено' })
    }
  }
  for (const e of data.to_pay) {
    items.push({
      key: `e${e.id}`, to: e.tournament_id ? `/accounting/t/${e.tournament_id}/money` : '/accounting/cash',
      title: `Заплатить ${aed(e.amount)}`, note: e.due_on ? `${e.title}, до ${day(e.due_on)}` : e.title,
    })
  }
  if (!items.length) return <p className="acc-muted">Всё сделано: {week && 'за эту неделю '}долгов и неоплаченных счетов нет.</p>
  return (
    <ul className="acc-todo">
      {items.slice(0, 5).map((i) => (
        <li key={i.key}>
          <Link to={i.to}>
            <Clock size={20} aria-hidden />
            <span><b>{i.title}</b><small>{i.note}</small></span>
            <ChevronRight size={18} aria-hidden />
          </Link>
        </li>
      ))}
      {items.length > 5 && <li className="acc-muted">И ещё {items.length - 5}</li>}
    </ul>
  )
}

function Chart({ rows }: { rows: TournamentRow[] }) {
  const peak = Math.max(...rows.flatMap((r) => [r.income, r.expenses]), 1)
  const power = 10 ** Math.floor(Math.log10(peak / 4))
  const step = [1, 2, 2.5, 5, 10].map((k) => k * power).find((s) => s * 4 >= peak) ?? peak / 4
  const top = step * Math.ceil(peak / step)
  const lines = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step)
  return (
    <>
      <div className="acc-chart">
        <div className="acc-grid" aria-hidden="true">
          {lines.map((v) => <span key={v} style={{ bottom: `${(v / top) * 100}%` }}>{v > 0 && money(v)}</span>)}
        </div>
        {rows.map((r) => (
          <Link
            key={r.id}
            to={`/accounting/t/${r.id}/result`}
            title={`${r.title}: доходы ${aed(r.income)}, расходы ${aed(r.expenses)}`}
          >
            <span className="acc-pair">
              <i className="acc-in" style={{ height: `${(r.income / top) * 100}%` }} />
              <i className="acc-out" style={{ height: `${(r.expenses / top) * 100}%` }} />
            </span>
            <b className={clsx(r.profit < 0 && 'acc-warn')}>{money(r.profit, true)}</b>
            <small>{r.title}</small>
            <small>{day(r.date)}</small>
          </Link>
        ))}
      </div>
      <p className="acc-muted acc-small">Число под столбиками показывает прибыль турнира в AED.</p>
    </>
  )
}

function TournamentTable({ rows }: { rows: TournamentRow[] }) {
  const navigate = useNavigate()
  if (!rows.length) return <p className="acc-muted">За этот период турниров нет.</p>
  return (
    <div className="acc-scroll">
      <table className="acc-table acc-table-wide">
        <thead>
          <tr>
            <th scope="col">Турнир</th><th scope="col">Дата</th><th scope="col" className="n">Игроков</th>
            <th scope="col" className="n">Доходы</th><th scope="col" className="n">Расходы</th>
            <th scope="col" className="n">Прибыль</th><th scope="col">Статус</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.id} className="acc-click" onClick={() => navigate(`/accounting/t/${t.id}`)}>
              <th scope="row"><Link to={`/accounting/t/${t.id}`}>{t.title}</Link></th>
              <td data-label="Дата">{day(t.date)}</td>
              <td data-label="Игроков" className="n">{t.players}</td>
              <td data-label="Доходы" className="n">{money(t.income)}</td>
              <td data-label="Расходы" className="n">{money(t.expenses)}</td>
              <td data-label="Прибыль" className={clsx('n', t.profit < 0 && 'acc-warn')}><b>{money(t.profit, true)}</b></td>
              <td data-label="Статус" className={clsx(statusNote(t) === 'не закрыт' && 'acc-warn')}>{statusNote(t)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
