import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CATEGORIES, acc, aed, day, money } from './api'
import type { Change } from './api'
import { EntryDialog } from './EntryDialog'
import { EntryList } from './EntryList'
import { ExportButton } from './ExportButton'
import { Button, Card, Chips, Kpi, Loading } from './ui'

type Filter = 'all' | 'in' | 'out'
const PAGE = 50

export function CashPage({ today }: { today: string }) {
  const [adding, setAdding] = useState<'income' | 'expense' | null>(null)
  const [filter, setFilter] = useState<Filter>('all')
  const [limit, setLimit] = useState(PAGE)
  const query = useQuery({ queryKey: ['acc', 'cash'], queryFn: acc.cash })
  const changes = useQuery({ queryKey: ['acc', 'changes'], queryFn: acc.changes })
  const [allChanges, setAllChanges] = useState(false)
  const data = query.data
  const moves = (data?.moves ?? []).filter(
    (m) => filter === 'all' || (m.kind === 'expense' || m.kind === 'payout') === (filter === 'out'),
  )

  return (
    <>
      <header className="acc-head">
        <h1>Общая касса</h1>
        <div className="acc-actions">
          <ExportButton />
          <Button onClick={() => setAdding('income')}>Добавить доход</Button>
          <Button variant="primary" onClick={() => setAdding('expense')}>Добавить расход</Button>
        </div>
      </header>
      {!data ? <Loading error={query.error} retry={() => void query.refetch()} /> : (
        <>
          <div className="acc-kpis acc-kpis-3">
            <Kpi hero label="Сейчас в кассе" value={aed(data.total)} note={data.on_balances > 0
              ? `Из них ${aed(data.on_balances)} лежат на балансах игроков`
              : 'Всё, что получили, минус всё, что оплатили'} />
            <Kpi label="Ещё придёт" value={aed(data.to_receive)} note="Долги по взносам и обещанные деньги" />
            <Kpi label="Нужно заплатить" value={aed(data.to_pay)} note="Записанные, но не оплаченные расходы" />
          </div>
          {data.taken_by.some((h) => h.id !== null) && (
            <Card title="Кто принял наличные">
              <ul className="acc-list">
                {data.taken_by.map((h) => (
                  <li key={h.id ?? 0}>
                    <span className="acc-list-text"><b>{h.name ?? 'Не отмечено, у кого'}</b><small>{h.id === null ? 'Записано без имени: до появления выбора или пополнение баланса' : 'Получено от игроков, расходы не вычтены'}</small></span>
                    <span className="acc-list-sum"><b>{aed(h.total)}</b></span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {data.ziina.length > 0 && (
            <Card title="Оплата через Ziina">
              <ul className="acc-list">
                {data.ziina.map((a) => (
                  <li key={a.no}>
                    <span className="acc-list-text"><b>{a.title}</b><small>Оплатили игроки, комиссия Ziina не вычтена. В кассу не входит</small></span>
                    <span className="acc-list-sum"><b>{aed(a.total)}</b></span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {data.reception > 0 && (
            <Card title="Оплата на ресепшене">
              <ul className="acc-list">
                <li>
                  <span className="acc-list-text"><b>Ресепшен</b><small>Игроки заплатили на ресепшене. В кассу не входит</small></span>
                  <span className="acc-list-sum"><b>{aed(data.reception)}</b></span>
                </li>
              </ul>
            </Card>
          )}
          {data.pending.length > 0 && (
            <Card title="Ждут оплаты">
              <EntryList rows={data.pending} today={today} showTournament />
            </Card>
          )}
          <Card
            title="Движение денег"
            aside={
              <Chips
                label="Показать"
                value={filter}
                options={[['all', 'Всё'], ['in', 'Пришло'], ['out', 'Ушло']]}
                onChange={setFilter}
              />
            }
          >
            {moves.length ? (
              <EntryList rows={moves.slice(0, limit)} today={today} showTournament />
            ) : (
              <p className="acc-muted">Записей пока нет. Взносы попадут сюда сами, когда вы отметите оплату в турнире.</p>
            )}
            {moves.length > limit && <Button onClick={() => setLimit(limit + PAGE)}>Показать ещё</Button>}
          </Card>
          {changes.data && changes.data.length > 0 && (
            <Card title="История исправлений">
              <ul className="acc-list">
                {(allChanges ? changes.data : changes.data.slice(0, 10)).map((c) => (
                  <li key={c.id}>
                    <span className="acc-list-text">
                      <b>{changeTitle(c)}</b>
                      <small>{changeDetails(c)}</small>
                      <small>{when(c.created_at)}, {c.author ?? 'удалённый профиль'}</small>
                    </span>
                  </li>
                ))}
              </ul>
              {!allChanges && changes.data.length > 10 && <Button onClick={() => setAllChanges(true)}>Показать ещё</Button>}
            </Card>
          )}
        </>
      )}
      {adding && <EntryDialog kind={adding} today={today} onClose={() => setAdding(null)} />}
    </>
  )
}

const when = (iso: string) =>
  new Date(iso).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })

function changeTitle({ action, before, after }: Change): string {
  if (action === 'merge') return `Объединили профили: ${before.title} и ${after?.title ?? ''}`
  const what = `${before.kind === 'fee' ? 'взнос, ' : ''}${before.title}`
  if (action === 'pay') return `${before.kind === 'income' ? 'Получили' : 'Оплатили'}: ${what}`
  return `${action === 'delete' ? 'Удалили' : 'Исправили'}: ${what}`
}

/** What it was and what it became, only for what has changed. */
function changeDetails(c: Change): string {
  const { before, after } = c
  if (c.action === 'merge') return 'Игры, взносы и баланс теперь на втором'
  if (!after) return [aed(before.amount ?? 0), c.tournament_before].filter(Boolean).join(', ')
  const paid = (e: Change['before']) => (e.is_paid ? 'оплачено' : 'не оплачено')
  const kind = (e: Change['before']) => (e.kind === 'income' ? 'доход' : 'расход')
  const pairs: [string, string, string][] = [
    ['сумма', money(before.amount ?? 0), money(after.amount ?? 0)],
    ['название', before.title, after.title],
    ['тип', kind(before), kind(after)],
    ['категория', CATEGORIES[before.category ?? 'other'], CATEGORIES[after.category ?? 'other']],
    ['турнир', c.tournament_before ?? 'нет', c.tournament_after ?? 'нет'],
    ['дата', day(before.occurred_on ?? ''), day(after.occurred_on ?? '')],
    ['срок', before.due_on ? day(before.due_on) : 'нет', after.due_on ? day(after.due_on) : 'нет'],
    ['оплата', paid(before), paid(after)],
    ['чек', before.has_receipt ? 'есть' : 'нет', after.has_receipt ? 'есть' : 'нет'],
  ]
  return pairs.filter(([, a, b]) => a !== b).map(([name, a, b]) => `${name}: было ${a}, стало ${b}`).join('; ')
}
