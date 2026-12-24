import { useState } from 'react'
import clsx from 'clsx'
import { CATEGORIES, acc, day, money } from './api'
import type { Entry } from './api'
import { EntryDialog } from './EntryDialog'
import { Button, ErrorNote, useSave } from './ui'

type Row = Entry & { tournament?: string | null; author?: string | null; holder?: string | null; balance?: number }

/** Expenses and income; a tap opens the entry, unpaid ones get a button. */
export function EntryList({ rows, today, locked, showTournament }: {
  rows: Row[]
  today: string
  locked?: boolean
  showTournament?: boolean
}) {
  const [editing, setEditing] = useState<Entry | null>(null)
  const pay = useSave((id: number) => acc.pay(id))
  return (
    <>
      <ErrorNote error={pay.error} />
      <ul className="acc-list">
        {rows.map((e) => {
          const isExpense = e.kind === 'expense'
          const isOut = isExpense || e.kind === 'payout'
          const onBalance = e.kind === 'deposit' || e.kind === 'payout'
          const editable = !locked && e.kind !== 'fee' && !onBalance
          const note = [
            day(e.occurred_on),
            e.kind === 'fee' ? 'взнос' : e.kind === 'deposit' ? 'пополнение баланса' : e.kind === 'payout' ? 'возврат с баланса' : isExpense ? CATEGORIES[e.category].toLowerCase() : 'доход',
            showTournament && !onBalance && (e.tournament ?? (e.tournament_id ? 'турнир удалён' : 'без турнира')),
            e.holder && `наличные у ${e.holder}`,
            e.author,
            isExpense && e.is_paid && !e.has_receipt && 'нет чека',
          ].filter(Boolean).join(', ')
          const text = <><b>{e.title}</b><small>{note}</small></>
          return (
            <li key={e.id}>
              {editable ? (
                <button type="button" className="acc-list-text" onClick={() => setEditing(e)}>{text}</button>
              ) : (
                <span className="acc-list-text">{text}</span>
              )}
              {!e.is_paid && (
                <span className="acc-pay">
                  <small className="acc-warn">
                    {e.due_on ? `до ${day(e.due_on)}` : isExpense ? 'не оплачено' : 'ждём'}
                  </small>
                  {!locked && (
                    <Button variant="primary" disabled={pay.isPending} onClick={() => pay.mutate(e.id)}>
                      {isExpense ? 'Оплатили' : 'Получили'}
                    </Button>
                  )}
                </span>
              )}
              <span className="acc-list-sum">
                <b className={clsx(!isOut && 'acc-plus')}>{money(isOut ? -e.amount : e.amount, true)}</b>
                {e.balance !== undefined && <small>в кассе {money(e.balance)}</small>}
              </span>
            </li>
          )
        })}
      </ul>
      {editing && (
        <EntryDialog
          kind={editing.kind === 'income' ? 'income' : 'expense'}
          entry={editing}
          today={today}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  )
}
