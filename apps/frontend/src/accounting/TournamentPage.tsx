import { useRef, useState } from 'react'
import { Link, NavLink, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Check as CheckIcon, ChevronLeft, Clock } from 'lucide-react'
import clsx from 'clsx'
import { CATEGORIES, FORMATS, acc, aed, day, httpStatus, money, parseAmount, planCost, players } from './api'
import type { Category, Entry, TournamentDetail } from './api'
import { EntryDialog } from './EntryDialog'
import { EntryList } from './EntryList'
import { PlanTab } from './PlanTab'
import { Button, Card, CategoryBars, Check, Chips, Confirm, Dialog, ErrorNote, Field, Kpi, Loading, Progress, useSave } from './ui'

const TABS = [['plan', 'Смета'], ['fees', 'Взносы'], ['money', 'Расходы'], ['result', 'Итог']] as const

export function TournamentPage({ today }: { today: string }) {
  const params = useParams()
  const id = Number(params.id)
  const query = useQuery({
    queryKey: ['acc', 'tournament', id],
    queryFn: () => acc.tournament(id),
    retry: (count, error) => !httpStatus(error) && count < 2,
  })
  const t = query.data
  if (!t) {
    return httpStatus(query.error) === 404 ? (
      <Card>
        <p className="acc-text">Такого турнира нет, возможно, его удалили.</p>
        <Link className="acc-btn acc-btn-secondary" to="/accounting">К обзору</Link>
      </Card>
    ) : <Loading error={query.error} retry={() => void query.refetch()} />
  }
  const tab = TABS.some(([key]) => key === params.tab) ? params.tab : t.started ? 'fees' : 'plan'
  return (
    <>
      <header className="acc-head acc-head-t">
        <Link to="/accounting" className="acc-back" aria-label="Назад к обзору"><ChevronLeft size={24} /></Link>
        <div>
          <h1>{t.title}</h1>
          <p className="acc-muted">
            {day(t.date, true)}, {FORMATS[t.format] ?? t.format}, {players(t.players)}
            {t.price > 0 ? `, взнос ${aed(t.price)}` : ', взнос не указан'}
          </p>
        </div>
      </header>
      {(t.status === 'draft' || t.status === 'registration') && <GameStatus key={`g${id}`} t={t} />}
      <nav className="acc-tabs" aria-label="Разделы турнира">
        {TABS.map(([key, label]) => (
          <NavLink key={key} to={`/accounting/t/${id}/${key}`} className={clsx(key === tab && 'active')} aria-current={key === tab ? 'page' : undefined}>
            {label}
          </NavLink>
        ))}
      </nav>
      {t.closed_at && tab !== 'result' && (
        <p className="acc-note">Турнир закрыт, записи менять нельзя. Открыть его снова можно на вкладке «Итог».</p>
      )}
      {tab === 'plan' && <PlanTab key={id} t={t} />}
      {tab === 'fees' && <FeesTab key={id} t={t} />}
      {tab === 'money' && <MoneyTab t={t} today={today} />}
      {tab === 'result' && <ResultTab t={t} />}
    </>
  )
}

/** A draft can be opened or deleted here; an open game has a link to share. */
function GameStatus({ t }: { t: TournamentDetail }) {
  const navigate = useNavigate()
  const [asking, setAsking] = useState<'open' | 'delete' | null>(null)
  const [copied, setCopied] = useState(false)
  const open = useSave(() => acc.openGame(t.id), () => setAsking(null))
  const remove = useSave(async () => {
    await acc.deleteGame(t.id)
    navigate('/accounting', { replace: true })
  })
  const copy = () => {
    void navigator.clipboard.writeText(t.link).then(() => setCopied(true), () => setCopied(false))
  }
  if (t.status === 'registration') {
    return (
      <div className="acc-note acc-row">
        <span>Записались {t.players} из {t.max_players}. Поделитесь ссылкой, чтобы игроки записались.</span>
        <Button onClick={copy}>{copied ? 'Ссылка скопирована' : 'Скопировать ссылку'}</Button>
      </div>
    )
  }
  return (
    <div className="acc-note acc-row">
      <span>Это черновик, записаться пока нельзя.</span>
      <span className="acc-actions">
        <Button variant="quiet" onClick={() => setAsking('delete')}>Удалить</Button>
        <Button variant="primary" onClick={() => setAsking('open')}>Открыть запись</Button>
      </span>
      {asking === 'open' && (
        <Confirm
          title="Открыть запись?"
          text="Игроки смогут записаться. Если к организатору привязан чат группы, бот отправит туда объявление."
          action="Открыть"
          busy={open.isPending}
          error={open.error}
          onConfirm={() => open.mutate(undefined)}
          onClose={() => setAsking(null)}
        />
      )}
      {asking === 'delete' && (
        <Confirm
          title="Удалить игру?"
          text={`«${t.title}», ${day(t.date, true)}. Вернуть её будет нельзя.`}
          action="Удалить"
          busy={remove.isPending}
          error={remove.error}
          onConfirm={() => remove.mutate(undefined)}
          onClose={() => setAsking(null)}
        />
      )}
    </div>
  )
}

const REMIND_PAUSE = 12 * 3600_000

const feeText = (names: TournamentDetail['holder_names']) => (fee: Entry) => fee.amount
  ? `${aed(fee.amount)}, ${day(fee.occurred_on)}${fee.from_balance ? ', с баланса' : fee.ziina ? `, ${fee.ziina}` : fee.at_reception ? ', на ресепшене' : fee.cash_holder_id ? `, наличные у ${names[fee.cash_holder_id] ?? 'удалённого профиля'}` : ''}`
  : fee.free_game ? 'бесплатная игра' : 'остальное не берём'
const feesText = ({ holder_names }: TournamentDetail, fees: Entry[]) =>
  fees.length === 1 && !fees[0].amount && !fees[0].free_game ? 'взнос не берём' : fees.map(feeText(holder_names)).join('; ')

function FeesTab({ t }: { t: TournamentDetail }) {
  const [filter, setFilter] = useState<'all' | 'paid' | 'wait'>('all')
  const [custom, setCustom] = useState<TournamentDetail['roster'][number] | null>(null)
  const [discount, setDiscount] = useState<TournamentDetail['roster'][number] | null>(null)
  const [asking, setAsking] = useState(false)
  const [sent, setSent] = useState<string | null>(null)
  const record = useSave(({ player, ...to }: { player: number; ziina?: number; reception?: boolean; holder?: number }) => acc.recordFee(t.id, player, to))
  const fromBalance = useSave((playerId: number) => acc.feeFromBalance(t.id, playerId))
  const freeGame = useSave((playerId: number) => acc.feeFreeGame(t.id, playerId))
  const paying = record.isPending || fromBalance.isPending || freeGame.isPending
  const undo = useSave((feeId: number) => acc.remove(feeId))
  const remind = useSave(
    () => acc.remind(t.id),
    (r) => {
      setAsking(false)
      setSent(
        `Отправили: ${players(r.sent)}.` +
          (r.unreachable ? ` Без Telegram: ${r.unreachable}, им напомните сами.` : ''),
      )
    },
  )

  const waiting = t.roster.filter((p) => p.due > 0 || !p.fees.length)
  const paid = t.roster.filter((p) => !waiting.includes(p))
  const left = waiting.reduce((sum, p) => sum + p.due, 0)
  const rows = filter === 'paid' ? paid : filter === 'wait' ? waiting : [...waiting, ...paid]
  const locked = Boolean(t.closed_at)
  const ziina: { no: number; title: string } | undefined = t.pay_accounts[0]
  const recently = t.reminded_at !== null && Date.now() - Date.parse(t.reminded_at) < REMIND_PAUSE

  // Paid in parts: the latest part goes first.
  const undoLast = (p: TournamentDetail['roster'][number]) => undo.mutate(p.fees[p.fees.length - 1].id)

  if (!t.roster.length) return <Card><p className="acc-muted">На турнир пока никто не записался.</p></Card>
  return (
    <>
      <Card>
        <div className="acc-fees-top">
          <span className="acc-kpi-hero acc-kpi">
            <span className="acc-muted">Сдали {paid.length} из {t.roster.length}</span>
            <strong>{aed(t.fees_received)}</strong>
          </span>
          {t.price > 0 && (
            <span className="acc-kpi acc-right">
              <span className="acc-muted">Ещё ждём</span>
              <strong>{aed(left)}</strong>
            </span>
          )}
        </div>
        <Progress value={paid.length} max={t.roster.length} />
      </Card>
      <div className="acc-row">
        <Chips
          label="Показать"
          value={filter}
          options={[['all', `Все ${t.roster.length}`], ['paid', `Сдали ${paid.length}`], ['wait', `Ждём ${waiting.length}`]]}
          onChange={setFilter}
        />
        {!locked && t.debt > 0 && (
          <Button disabled={recently} onClick={() => setAsking(true)}>
            {recently ? 'Напоминание отправлено' : 'Напомнить в Telegram'}
          </Button>
        )}
      </div>
      {sent && <p className="acc-note" role="status">{sent}</p>}
      <ErrorNote error={record.error ?? fromBalance.error ?? freeGame.error ?? undo.error} />
      <Card>
        <ul className="acc-list">
          {rows.map((p) => (
            <li key={p.id}>
              <span className="acc-list-text">
                <b>{p.name}</b>
                <small className={clsx(waiting.includes(p) && t.started && 'acc-warn')}>
                  {!waiting.includes(p)
                    ? <><CheckIcon size={14} aria-hidden /> {feesText(t, p.fees)}{discountText(t, p)}{p.left && ', снялся с турнира'}</>
                    : <><Clock size={14} aria-hidden /> {p.fees.length > 0 && `${feesText(t, p.fees)}; `}ждём{p.fees.length > 0 && ' ещё'}{p.due > 0 && ` ${aed(p.due)}`}{discountText(t, p)}{p.pays_cash && ', наличными на месте'}{p.balance > 0 && `, на балансе ${money(p.balance)}`}{p.left && ', снялся позже срока'}</>}
                </small>
              </span>
              {!locked && (!waiting.includes(p) ? (
                <Button variant="quiet" disabled={undo.isPending} onClick={() => undoLast(p)}>Отменить</Button>
              ) : (
                <span className="acc-pay">
                  {p.fees.length > 0 && <Button variant="quiet" disabled={undo.isPending} onClick={() => undoLast(p)}>Отменить</Button>}
                  {t.price > 0 && <Button variant="quiet" onClick={() => setCustom(p)}>Другая сумма</Button>}
                  {t.price > 0 && <Button variant="quiet" onClick={() => setDiscount(p)}>Скидка</Button>}
                  {t.price > 0 && p.free_games > 0 && !p.fees.length && (
                    <Button disabled={paying} onClick={() => freeGame.mutate(p.id)}>Бесплатная игра</Button>
                  )}
                  {t.price > 0 && p.balance >= p.due && (
                    <Button disabled={paying} onClick={() => fromBalance.mutate(p.id)}>
                      С баланса
                    </Button>
                  )}
                  {t.price > 0 && ziina && (
                    <Button disabled={paying} onClick={() => record.mutate({ player: p.id, ziina: ziina.no })}>
                      На {ziina.title}
                    </Button>
                  )}
                  {t.price > 0 && (
                    <Button disabled={paying} onClick={() => record.mutate({ player: p.id, reception: true })}>
                      На ресепшене
                    </Button>
                  )}
                  {t.price > 0 && t.cash_holders.map((h) => (
                    <Button key={h.id} variant="primary" disabled={paying} onClick={() => record.mutate({ player: p.id, holder: h.id })}>
                      Наличные: {h.name}
                    </Button>
                  ))}
                  {!(t.price > 0 && t.cash_holders.length) && <Button
                    variant="primary"
                    disabled={paying}
                    onClick={() => (t.price > 0 ? record.mutate({ player: p.id }) : setCustom(p))}
                  >
                    {t.price > 0 ? 'Наличными' : 'Сдал взнос'}
                  </Button>}
                </span>
              ))}
            </li>
          ))}
          {!rows.length && <li className="acc-muted">Здесь никого нет.</li>}
        </ul>
      </Card>
      {discount && <DiscountDialog t={t} player={discount} onClose={() => setDiscount(null)} />}
      {custom && <CustomFee t={t} player={custom} onClose={() => setCustom(null)} />}
      {asking && (
        <Confirm
          title="Напомнить о взносе?"
          text={`Бот напишет каждому, кто не сдал (${players(t.debtors)}): «Напоминаем про взнос за турнир ${t.title}» и сколько осталось сдать. Повторить можно через 12 часов.`}
          action="Отправить"
          busy={remind.isPending}
          error={remind.error}
          onConfirm={() => remind.mutate(undefined)}
          onClose={() => setAsking(false)}
        />
      )}
    </>
  )
}

const discountText = (t: TournamentDetail, p: TournamentDetail['roster'][number]) =>
  p.price < t.price ? `, скидка ${aed(t.price - p.price)}` : ''

function DiscountDialog({ t, player, onClose }: {
  t: TournamentDetail
  player: TournamentDetail['roster'][number]
  onClose: () => void
}) {
  const has = player.price < t.price
  const [text, setText] = useState(has ? money(player.price) : '')
  const amount = parseAmount(text)
  const valid = amount !== null && amount > 0 && amount < t.price && amount % 100 === 0
  const save = useSave((price: number | null) => acc.setPrice(t.id, player.id, price), onClose)
  return (
    <Dialog title={`Скидка: ${player.name}`} onClose={onClose}>
      <form
        className="acc-form"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid && !save.isPending) save.mutate(amount)
        }}
      >
        <Field label="Сколько платит за эту игру, AED" className="acc-amount" inputMode="numeric" autoFocus value={text} onChange={(e) => setText(e.target.value)}
          hint={valid ? `Скидка ${aed(t.price - amount)}` : text ? `Целое число меньше ${money(t.price)}` : `Обычная цена ${aed(t.price)}`} />
        <ErrorNote error={save.error} />
        <Button type="submit" variant="primary" disabled={!valid || save.isPending}>Сохранить</Button>
        {has && <Button variant="quiet" disabled={save.isPending} onClick={() => save.mutate(null)}>Убрать скидку</Button>}
      </form>
    </Dialog>
  )
}

function CustomFee({ t, player, onClose }: {
  t: TournamentDetail
  player: TournamentDetail['roster'][number]
  onClose: () => void
}) {
  const [text, setText] = useState(player.due ? money(player.due) : '')
  const [free, setFree] = useState(false)
  // Where the money is: 'cash', 'reception', 'h' + the admin who took it, or a Ziina number.
  // With several people taking cash nothing is chosen in advance.
  const [to, setTo] = useState(t.cash_holders.length ? '' : 'cash')
  const amount = free ? 0 : parseAmount(text)
  // Sent again after a lost answer, the same sum is recorded once.
  const sent = useRef({ amount: -1, to: '', id: '' })
  const save = useSave(() => {
    const value = amount ?? 0
    if (sent.current.amount !== value || sent.current.to !== to) sent.current = { amount: value, to, id: crypto.randomUUID() }
    return acc.recordFee(t.id, player.id, {
      amount: value, 
      ziina: Number(to) || undefined, reception: to === 'reception', holder: to.startsWith('h') ? Number(to.slice(1)) : undefined,
      requestId: sent.current.id,
    })
  }, onClose)
  const ready = amount !== null && Boolean(to || !amount)
  const rest = amount !== null && !free ? player.due - amount : 0
  return (
    <Dialog title={player.name} onClose={onClose}>
      <form
        className="acc-form"
        onSubmit={(e) => {
          e.preventDefault()
          if (ready && !save.isPending) save.mutate(undefined)
        }}
      >
        {!free && (
          <Field label="Сколько сдал, AED" className="acc-amount" inputMode="decimal" autoFocus value={text} onChange={(e) => setText(e.target.value)}
            hint={rest > 0 ? `Останется сдать ${aed(rest)}` : undefined} />
        )}
        {!free && (
          <Chips
            label="Куда пришли деньги"
            value={to}
            options={[
              ...(t.cash_holders.length ? t.cash_holders.map((h): [string, string] => [`h${h.id}`, `Наличные: ${h.name}`]) : [['cash', 'Наличные'] as [string, string]]),
              ...t.pay_accounts.map((a): [string, string] => [String(a.no), a.title]), ['reception', 'Ресепшен'],
            ]}
            onChange={setTo}
          />
        )}
        <Check label={player.fees.length ? 'Остаток с этого игрока не берём' : 'Взнос с этого игрока не берём'} checked={free} onChange={setFree} />
        <ErrorNote error={save.error} />
        <Button type="submit" variant="primary" disabled={!ready || save.isPending}>Сохранить</Button>
      </form>
    </Dialog>
  )
}

function MoneyTab({ t, today }: { t: TournamentDetail; today: string }) {
  const [adding, setAdding] = useState<'income' | 'expense' | null>(null)
  const locked = Boolean(t.closed_at)
  const own = t.entries.filter((e) => e.kind !== 'fee')
  const pending = own.filter((e) => !e.is_paid)
  const expenses = own.filter((e) => e.is_paid && e.kind === 'expense')
  const income = own.filter((e) => e.is_paid && e.kind === 'income')
  return (
    <>
      <div className="acc-kpis acc-kpis-3">
        <Kpi hero label="Расходы турнира" value={aed(t.expenses)} note={t.unpaid ? `Осталось оплатить ${money(t.unpaid)}` : 'Всё оплачено'} />
        <Kpi label="На одного игрока" value={t.players ? aed(Math.round(t.expenses / t.players / 100) * 100) : '—'} note={t.price ? `При взносе ${aed(t.price)}` : undefined} />
        <Kpi label="Доходы кроме взносов" value={aed(t.other_income)} note="Спонсоры и другое" />
      </div>
      {!locked && (
        <div className="acc-actions">
          <Button variant="primary" onClick={() => setAdding('expense')}>Добавить расход</Button>
          <Button onClick={() => setAdding('income')}>Добавить доход</Button>
        </div>
      )}
      <div className="acc-cols">
        <div className="acc-stack">
          {pending.length > 0 && <Card title="Ждут оплаты"><EntryList rows={pending} today={today} locked={locked} /></Card>}
          <Card title="Оплаченные расходы">
            {expenses.length ? <EntryList rows={expenses} today={today} locked={locked} /> : <p className="acc-muted">Пока ничего не записано.</p>}
          </Card>
          {income.length > 0 && <Card title="Доходы"><EntryList rows={income} today={today} locked={locked} /></Card>}
        </div>
        <Card title="По категориям"><CategoryBars data={t.by_category} /></Card>
      </div>
      {adding && <EntryDialog kind={adding} tournamentId={t.id} today={today} onClose={() => setAdding(null)} />}
    </>
  )
}

function ResultTab({ t }: { t: TournamentDetail }) {
  const close = useSave(() => acc.close(t.id))
  const reopen = useSave(() => acc.reopen(t.id))
  const plan = t.plan
  const planned = plan ? plan.price * plan.players + plan.sponsor - planCost(plan) : null
  const finished = t.status === 'completed' || t.status === 'cancelled'
  const steps: [boolean, string, string?][] = [
    [finished, 'Турнир завершён в приложении'],
    [!t.debt, t.debt ? `Собрать взносы: ${aed(t.debt)}` : 'Взносы собраны', t.debt ? players(t.debtors) : undefined],
    [!t.unpaid, t.unpaid ? `Оплатить расходы: ${aed(t.unpaid)}` : 'Расходы оплачены'],
    [!t.income_pending, t.income_pending ? `Получить: ${aed(t.income_pending)}` : 'Доходы получены'],
  ]
  const average = t.players ? (t.fees_received + t.debt) / t.players : 0
  const toZero = average ? Math.max(0, Math.ceil((t.expenses - t.other_income) / average)) : null
  return (
    <>
      <div className="acc-kpis">
        <Kpi
          hero
          label="Прибыль турнира"
          value={aed(t.profit)}
          note={planned === null ? 'Идёт в общую кассу' : `По плану ${money(planned)}`}
        />
        <Kpi label="Доходы" value={aed(t.income)} note={t.debt + t.income_pending ? `Ещё ждём ${money(t.debt + t.income_pending)}` : 'Всё получено'} />
        <Kpi label="Расходы" value={aed(t.expenses)} note={t.unpaid ? `Не оплачено ${money(t.unpaid)}` : 'Всё оплачено'} />
        <Kpi
          label="Окупаемость"
          value={toZero === null ? '—' : toZero > t.players ? 'Не окупился' : `${toZero} из ${t.players}`}
          note={toZero !== null && toZero <= t.players ? 'столько взносов закрыли расходы' : undefined}
        />
      </div>
      <div className="acc-cols">
        <Card title={plan ? 'План и факт' : 'Итог по статьям'} aside={<span className="acc-muted">в AED</span>}>
          <PlanFact t={t} />
        </Card>
        <Card title={t.closed_at ? 'Турнир закрыт' : 'Что осталось до закрытия'}>
          {t.closed_at ? (
            <>
              <p className="acc-text">Записи защищены от случайных изменений.</p>
              <ErrorNote error={reopen.error} />
              <Button disabled={reopen.isPending} onClick={() => reopen.mutate(undefined)}>Открыть снова</Button>
            </>
          ) : (
            <>
              <ul className="acc-steps">
                {steps.map(([done, text, note]) => (
                  <li key={text} className={clsx(done && 'done')}>
                    <i aria-hidden="true">{done && <CheckIcon size={14} />}</i>
                    <span>{text}<span className="sr-only">{done ? ', готово' : ', не готово'}</span></span>
                    {note && <small>{note}</small>}
                  </li>
                ))}
              </ul>
              <ErrorNote error={close.error} />
              <Button variant="primary" disabled={close.isPending || !steps.every(([done]) => done)} onClick={() => close.mutate(undefined)}>
                Закрыть турнир
              </Button>
              <p className="acc-muted acc-small">Закрытый турнир не изменить случайно. Его можно открыть снова.</p>
            </>
          )}
        </Card>
      </div>
    </>
  )
}

function PlanFact({ t }: { t: TournamentDetail }) {
  const p = t.plan
  const courts = p ? Math.round(p.courts * p.hours * p.court_rate) : 0
  const cats = (Object.keys(CATEGORIES) as Category[]).map((c) => ({
    name: CATEGORIES[c],
    plan: p ? (c === 'courts' ? courts : p[c]) : 0,
    fact: t.by_category[c] ?? 0,
  }))
  const fees = { name: 'Взносы игроков', plan: p ? p.price * p.players : 0, fact: t.fees_received + t.debt }
  const extra = { name: 'Спонсоры и другое', plan: p?.sponsor ?? 0, fact: t.other_income }
  const cost = p ? planCost(p) : 0
  const incomePlan = fees.plan + extra.plan
  const row = (r: { name: string; plan: number; fact: number }, strong = false, isCost = false) => {
    const diff = r.fact - r.plan
    return (
      <tr key={r.name} className={clsx(strong && 'acc-strong')}>
        <th scope="row">{r.name}</th>
        {p && <td className="n">{money(r.plan)}</td>}
        <td className="n">{money(r.fact)}</td>
        {p && <td className={clsx('n', (isCost ? diff > 0 : diff < 0) && 'acc-warn')}>{money(diff, true)}</td>}
      </tr>
    )
  }
  return (
    <table className="acc-table">
      <thead>
        <tr>
          <th scope="col">Статья</th>
          {p && <th scope="col" className="n">План</th>}
          <th scope="col" className="n">Факт</th>
          {p && <th scope="col" className="n">Разница</th>}
        </tr>
      </thead>
      <tbody>
        {row(fees)}
        {(extra.plan > 0 || extra.fact > 0) && row(extra)}
        {row({ name: 'Всего доходов', plan: incomePlan, fact: t.income }, true)}
        {cats.filter((c) => c.plan || c.fact).map((c) => row(c, false, true))}
        {row({ name: 'Всего расходов', plan: cost, fact: t.expenses }, true, true)}
        {row({ name: 'Прибыль', plan: incomePlan - cost, fact: t.profit }, true)}
      </tbody>
    </table>
  )
}
