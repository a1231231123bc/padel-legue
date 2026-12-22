import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { acc, aed } from './api'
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
        </>
      )}
      {adding && <EntryDialog kind={adding} today={today} onClose={() => setAdding(null)} />}
    </>
  )
}
