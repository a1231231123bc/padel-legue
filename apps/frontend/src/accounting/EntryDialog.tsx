import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CATEGORIES, acc, day, money, parseAmount } from './api'
import type { Category, Entry, EntryInput } from './api'
import { Button, Check, Chips, Dialog, ErrorNote, Field, useSave } from './ui'

/** New or existing expense / income. */
export function EntryDialog({ kind: initialKind, tournamentId = null, entry, today, onClose }: {
  kind: 'income' | 'expense'
  tournamentId?: number | null
  entry?: Entry
  today: string
  onClose: () => void
}) {
  const [kind, setKind] = useState(initialKind)
  const [amount, setAmount] = useState(entry ? money(entry.amount) : '')
  const [category, setCategory] = useState<Category>(entry?.category ?? 'courts')
  const [title, setTitle] = useState(entry?.title ?? '')
  const [tournament, setTournament] = useState(entry ? entry.tournament_id : tournamentId)
  const [date, setDate] = useState(entry?.occurred_on ?? today)
  const [paid, setPaid] = useState(entry?.is_paid ?? true)
  const [due, setDue] = useState(entry?.due_on ?? '')
  const [receipt, setReceipt] = useState(entry?.has_receipt ?? false)
  const [removing, setRemoving] = useState(false)
  const tournaments = useQuery({ queryKey: ['acc', 'tournaments'], queryFn: acc.tournaments })

  const isExpense = kind === 'expense'
  const fils = parseAmount(amount)
  // The category name is a good enough description for courts, balls and so on.
  const finalTitle = title.trim() || (isExpense && category !== 'other' ? CATEGORIES[category] : '')
  const valid = Boolean(fils && finalTitle && date)

  // The same data sent again (the answer was lost) keeps its id, so the server
  // writes one entry; corrected data is a new request.
  const sent = useRef({ key: '', id: '' })
  const save = useSave(
    () => {
      const body: EntryInput = {
        kind,
        tournament_id: tournament,
        category: isExpense ? category : 'other',
        title: finalTitle,
        amount: fils ?? 0,
        is_paid: paid,
        occurred_on: date,
        due_on: !paid && due ? due : null,
        has_receipt: isExpense && receipt,
      }
      const key = JSON.stringify(body)
      if (sent.current.key !== key) sent.current = { key, id: crypto.randomUUID() }
      return acc.saveEntry(body, sent.current.id, entry?.id)
    },
    onClose,
  )
  const remove = useSave(() => acc.remove(entry!.id), onClose)

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (valid && !save.isPending) save.mutate(undefined)
  }

  return (
    <Dialog title={entry ? 'Изменить запись' : isExpense ? 'Новый расход' : 'Новый доход'} onClose={onClose}>
      <form className="acc-form" onSubmit={submit}>
        <Chips
          label="Тип записи"
          value={kind}
          options={[['expense', 'Расход'], ['income', 'Доход']]}
          onChange={setKind}
        />
        <Field
          label="Сумма, AED"
          className="acc-amount"
          inputMode="decimal"
          autoFocus={!entry}
          autoComplete="off"
          placeholder="0"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          hint={amount && fils === null ? 'Введите число, например 250 или 99,50' : undefined}
        />
        {isExpense && (
          <Chips
            label="Категория"
            value={category}
            options={Object.entries(CATEGORIES) as [Category, string][]}
            onChange={setCategory}
          />
        )}
        <Field
          label={isExpense ? 'За что' : 'От кого и за что'}
          maxLength={200}
          value={title}
          placeholder={isExpense ? (category === 'other' ? 'Например, такси' : CATEGORIES[category]) : 'Например, спонсор'}
          onChange={(e) => setTitle(e.target.value)}
        />
        <div className="acc-field">
          <label htmlFor="acc-tournament">Турнир</label>
          <select
            id="acc-tournament"
            value={tournament ?? ''}
            onChange={(e) => setTournament(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">Без турнира, общая запись</option>
            {tournaments.data?.map((t) => (
              <option key={t.id} value={t.id}>{t.title}, {day(t.date, true)}</option>
            ))}
          </select>
        </div>
        <Chips
          label="Оплата"
          value={paid ? 'yes' : 'no'}
          options={isExpense ? [['yes', 'Уже оплачено'], ['no', 'Ещё не оплачено']] : [['yes', 'Уже получили'], ['no', 'Ещё ждём']]}
          onChange={(v) => setPaid(v === 'yes')}
        />
        <div className="acc-fields">
          <Field label="Дата" type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
          {!paid && (
            <Field
              label={isExpense ? 'Заплатить до' : 'Получить до'}
              type="date"
              value={due}
              onChange={(e) => setDue(e.target.value)}
            />
          )}
        </div>
        {isExpense && <Check label="Чек есть" checked={receipt} onChange={setReceipt} />}
        <ErrorNote error={save.error ?? remove.error} />
        <Button type="submit" variant="primary" disabled={!valid || save.isPending}>
          Сохранить
        </Button>
        {entry && (
          <Button
            disabled={remove.isPending}
            onClick={() => (removing ? remove.mutate(undefined) : setRemoving(true))}
          >
            {removing ? 'Точно удалить?' : 'Удалить запись'}
          </Button>
        )}
      </form>
    </Dialog>
  )
}
