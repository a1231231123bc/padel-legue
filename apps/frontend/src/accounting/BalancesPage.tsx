import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { acc, aed, day, money, parseAmount, plural } from './api'
import type { BalanceMove, PlayerBalance } from './api'
import { Button, Card, Check, Chips, Confirm, Dialog, ErrorNote, Field, Kpi, Loading, useSave } from './ui'

const PAGE = 50

/** Cash the players left in advance; entry fees are taken from it. */
export function BalancesPage() {
  const [search, setSearch] = useState('')
  const [limit, setLimit] = useState(PAGE)
  const [openId, setOpenId] = useState<number | null>(null)
  const query = useQuery({ queryKey: ['acc', 'balances'], queryFn: acc.balances })
  const data = query.data
  const text = search.trim().toLowerCase().replace(/^@/, '')
  const rows = (data?.players ?? []).filter((p) =>
    text ? `${p.name} ${p.username ?? ''}`.toLowerCase().includes(text) : true,
  )
  const holders = data?.players.filter((p) => p.balance > 0).length ?? 0
  const opened = data?.players.find((p) => p.id === openId)

  return (
    <>
      <header className="acc-head"><h1>Балансы игроков</h1></header>
      {!data ? <Loading error={query.error} retry={() => void query.refetch()} /> : (
        <>
          <Kpi
            hero
            label="На балансах сейчас"
            value={aed(data.total)}
            note={holders
              ? `${plural(holders, 'игрок', 'игрока', 'игроков')} с деньгами на балансе`
              : 'Игрок может оставить деньги вперёд, а взносы списывать с баланса'}
          />
          <Card title="Игроки">
            <Field
              label="Найти игрока"
              type="search"
              autoComplete="off"
              placeholder="Имя или ник в Telegram"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setLimit(PAGE)
              }}
            />
            <ul className="acc-list">
              {rows.slice(0, limit).map((p) => (
                <li key={p.id}>
                  <button type="button" className="acc-list-text" onClick={() => setOpenId(p.id)}>
                    <b>{p.name}</b>
                    {(p.username || p.manual) && (
                      <small>{[p.username && `@${p.username}`, p.manual && 'добавлен вручную'].filter(Boolean).join(', ')}</small>
                    )}
                  </button>
                  <span className="acc-list-sum">
                    {p.free_games > 0 && <small>{freeGamesText(p.free_games)}</small>}
                    <b className={clsx(p.balance > 0 ? 'acc-plus' : 'acc-muted')}>{aed(p.balance)}</b>
                  </span>
                  <Button onClick={() => setOpenId(p.id)}>Открыть</Button>
                </li>
              ))}
              {!rows.length && (
                <li className="acc-muted">Никого не нашли. Игрок появится здесь, когда хотя бы раз откроет приложение или запишется на игру.</li>
              )}
            </ul>
            {rows.length > limit && <Button onClick={() => setLimit(limit + PAGE)}>Показать ещё</Button>}
          </Card>
        </>
      )}
      {opened && <BalanceDialog key={opened.id} player={opened} players={data?.players ?? []} onClose={() => setOpenId(null)} />}
    </>
  )
}

const MOVE_TEXT: Record<string, string> = {
  manual_credit: 'Пополнение наличными',
  manual_debit: 'Вернули наличными',
  tournament_debit: 'Взнос',
  tournament_refund_credit: 'Возврат взноса',
  booking_debit: 'Бронь корта',
  cancellation_credit: 'Возврат за бронь',
}

const moveText = (m: BalanceMove) =>
  [MOVE_TEXT[m.type] ?? 'Операция', m.tournament && `«${m.tournament}»`].filter(Boolean).join(' ')

/** The player has opened the app and got a second profile: join it with this one. */
function MergeForm({ player, players, onClose }: {
  player: PlayerBalance
  players: PlayerBalance[]
  onClose: () => void
}) {
  const [into, setInto] = useState<number | null>(null)
  const [asking, setAsking] = useState(false)
  const target = players.find((p) => p.id === into)
  const merge = useSave(() => acc.mergePlayer(player.id, into ?? 0), onClose)
  const real = players.filter((p) => !p.manual).sort((a, b) => a.name.localeCompare(b.name, 'ru'))
  return (
    <div className="acc-form">
      <div className="acc-field">
        <label htmlFor="acc-merge">Игрок уже зашёл в приложение сам?</label>
        <select
          id="acc-merge"
          value={into ?? ''}
          onChange={(e) => {
            setInto(e.target.value ? Number(e.target.value) : null)
            merge.reset()
          }}
        >
          <option value="">Выберите его профиль</option>
          {real.map((p) => (
            <option key={p.id} value={p.id}>{p.name}{p.username ? `, @${p.username}` : ''}</option>
          ))}
        </select>
      </div>
      <Button disabled={!target} onClick={() => setAsking(true)}>Объединить профили</Button>
      {asking && target && (
        <Confirm
          title="Объединить профили?"
          text={`Игры, взносы и баланс «${player.name}» перейдут к «${target.name}»${target.username ? ` (@${target.username})` : ''}, а профиль, добавленный вручную, исчезнет. Разделить их обратно будет нельзя.`}
          action="Объединить"
          busy={merge.isPending}
          error={merge.error}
          onConfirm={() => merge.mutate(undefined)}
          onClose={() => setAsking(false)}
        />
      )}
    </div>
  )
}

const freeGamesText = (n: number) => plural(n, 'бесплатная игра', 'бесплатные игры', 'бесплатных игр')

/** "2026-12-23" → "2026-12-31" */
function monthEnd(today: string): string {
  const [year, month] = today.split('-').map(Number)
  return `${today.slice(0, 8)}${new Date(year, month, 0).getDate()}`
}

/** An admin gives free games; each covers one entry fee. */
function FreeGames({ player }: { player: PlayerBalance }) {
  const today = useQuery({ queryKey: ['acc', 'me'], queryFn: acc.me }).data?.today
  const [text, setText] = useState('')
  const [until, setUntil] = useState<string | null>(null) // null: not touched, the end of the month
  const [endless, setEndless] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const requestId = useRef(crypto.randomUUID())
  const grants = useQuery({ queryKey: ['acc', 'free-games', player.id], queryFn: () => acc.freeGames(player.id) })
  const last = until ?? (today ? monthEnd(today) : '')
  const games = /^\d{1,3}$/.test(text.trim()) ? Number(text) : 0
  const valid = games > 0 && games <= 100 && (endless || (Boolean(last) && (!today || last >= today)))
  const give = useSave(
    () => acc.giveFreeGames(player.id, { games, valid_until: endless ? null : last, request_id: requestId.current }),
    () => {
      requestId.current = crypto.randomUUID()
      setDone(`Начислили ${freeGamesText(games)}`)
      setText('')
    },
  )
  const takeBack = useSave((id: number) => acc.takeBackFreeGames(id))
  const change = (apply: () => void) => {
    apply()
    requestId.current = crypto.randomUUID()
    setDone(null)
    give.reset()
  }
  return (
    <section className="acc-stack" aria-label="Бесплатные игры">
      <form
        className="acc-form"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid && !give.isPending) give.mutate(undefined)
        }}
      >
        <h3>Бесплатные игры</h3>
        <Field
          label="Сколько игр начислить"
          inputMode="numeric"
          autoComplete="off"
          placeholder="0"
          disabled={give.isPending}
          value={text}
          onChange={(e) => change(() => setText(e.target.value))}
          hint={text && (games < 1 || games > 100) ? 'Введите число от 1 до 100' : undefined}
        />
        {!endless && (
          <Field
            label="Действуют для игр до этой даты включительно"
            type="date"
            min={today}
            disabled={give.isPending}
            value={last}
            onChange={(e) => change(() => setUntil(e.target.value))}
          />
        )}
        <Check label="Без срока" checked={endless} onChange={(v) => change(() => setEndless(v))} />
        <p className="acc-muted">
          Одна игра закрывает один взнос. В доходы и в кассу за неё ничего не попадёт, долга у игрока не будет. Бот пришлёт ему сообщение.
        </p>
        <ErrorNote error={give.error ?? takeBack.error} />
        {done && <p className="acc-note" role="status">{done}</p>}
        <Button type="submit" variant="primary" disabled={!valid || give.isPending}>Начислить игры</Button>
      </form>
      {(grants.data?.length ?? 0) > 0 && (
        <ul className="acc-list" aria-label="Начисленные бесплатные игры">
          {grants.data?.map((g) => (
            <li key={g.id}>
              <span className="acc-list-text">
                <b>{freeGamesText(g.games)}, использовано {g.used}</b>
                <small>
                  {[
                    g.revoked ? 'остаток отозван' : g.valid_until ? `${g.expired ? 'срок истёк' : 'до'} ${day(g.valid_until, true)}` : 'без срока',
                    `начислено ${day(g.created_at, true)}`,
                    g.author,
                  ].filter(Boolean).join(', ')}
                </small>
              </span>
              {g.left > 0 && !g.expired && (
                <Button variant="quiet" disabled={takeBack.isPending} onClick={() => takeBack.mutate(g.id)}>Отозвать</Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function BalanceDialog({ player, players, onClose }: {
  player: PlayerBalance
  players: PlayerBalance[]
  onClose: () => void
}) {
  const [direction, setDirection] = useState<'in' | 'out'>('in')
  const [text, setText] = useState('')
  const [done, setDone] = useState<string | null>(null)
  // One id per operation: if the answer is lost and the admin taps again,
  // the server does not move the money twice.
  const requestId = useRef(crypto.randomUUID())
  const history = useQuery({
    queryKey: ['acc', 'balance', player.id],
    queryFn: () => acc.balance(player.id),
  })
  const amount = parseAmount(text)
  const tooMuch = direction === 'out' && amount !== null && amount > player.balance
  const valid = Boolean(amount) && !tooMuch
  const save = useSave(
    () => acc.changeBalance(player.id, { amount: amount ?? 0, direction, request_id: requestId.current }),
    () => {
      requestId.current = crypto.randomUUID()
      setDone(direction === 'in' ? `Зачислили ${aed(amount ?? 0)}` : `Вернули ${aed(amount ?? 0)}`)
      setText('')
    },
  )
  const change = (apply: () => void) => {
    apply()
    requestId.current = crypto.randomUUID()
    setDone(null)
    save.reset()
  }

  return (
    <Dialog title={player.name} onClose={onClose}>
      <div className="acc-kpi acc-kpi-hero">
        <span className="acc-muted">На балансе</span>
        <strong>{aed(player.balance)}</strong>
      </div>
      <form
        className="acc-form"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid && !save.isPending) save.mutate(undefined)
        }}
      >
        <Chips
          label="Что сделать"
          value={direction}
          options={[['in', 'Пополнить'], ['out', 'Вернуть деньги']]}
          onChange={(v) => !save.isPending && change(() => setDirection(v))}
        />
        <Field
          label={direction === 'in' ? 'Сколько наличных принесли, AED' : 'Сколько наличных отдали, AED'}
          className="acc-amount"
          inputMode="decimal"
          autoComplete="off"
          placeholder="0"
          disabled={save.isPending}
          value={text}
          onChange={(e) => change(() => setText(e.target.value))}
          hint={tooMuch
            ? `На балансе только ${aed(player.balance)}`
            : text && amount === null ? 'Введите число, например 1000 или 99,50' : undefined}
        />
        <p className="acc-muted">
          {direction === 'in'
            ? 'Деньги попадут в общую кассу и на баланс игрока. Бот пришлёт ему сообщение.'
            : 'Деньги уйдут из общей кассы и с баланса игрока. Бот пришлёт ему сообщение.'}
        </p>
        <ErrorNote error={save.error} />
        {done && <p className="acc-note" role="status">{done}</p>}
        <Button type="submit" variant="primary" disabled={!valid || save.isPending}>
          {direction === 'in' ? 'Зачислить на баланс' : 'Списать с баланса'}
        </Button>
      </form>
      <FreeGames player={player} />
      {player.manual && <MergeForm player={player} players={players} onClose={onClose} />}
      {history.data && history.data.moves.length > 0 && (
        <ul className="acc-list" aria-label="История баланса">
          {history.data.moves.map((m) => (
            <li key={m.id}>
              <span className="acc-list-text"><b>{moveText(m)}</b><small>{day(m.created_at, true)}</small></span>
              <span className="acc-list-sum">
                <b className={clsx(m.amount > 0 && 'acc-plus')}>{money(m.amount, true)}</b>
                <small>на балансе {money(m.balance_after)}</small>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  )
}
