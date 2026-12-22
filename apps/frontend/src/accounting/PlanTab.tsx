import { useState } from 'react'
import clsx from 'clsx'
import { acc, aed, money, planCost } from './api'
import type { Plan, TournamentDetail } from './api'
import { Button, Card, ErrorNote, Field, Progress, useSave } from './ui'

const AMOUNTS: [keyof Plan, string][] = [
  ['price', 'Взнос с игрока, AED'],
  ['players', 'Сколько игроков придёт'],
  ['courts', 'Кортов'],
  ['hours', 'Часов'],
  ['court_rate', 'Корт за час, AED'],
  ['balls', 'Мячи, AED'],
  ['prizes', 'Призы, AED'],
  ['photo', 'Фото и видео, AED'],
  ['food', 'Вода и еда, AED'],
  ['other', 'Другое, AED'],
  ['sponsor', 'Даст спонсор, AED'],
]
const WHOLE = new Set<keyof Plan>(['players', 'courts'])
const PLAIN = new Set<keyof Plan>(['players', 'courts', 'hours'])

type Draft = Record<keyof Plan, string>

function startPlan(t: TournamentDetail): Plan {
  if (t.plan) return t.plan
  // Prices rarely change between tournaments, so start from the last plan.
  const last = t.previous_plan
  return {
    price: t.price,
    players: t.max_players,
    courts: t.courts_count,
    hours: last?.hours ?? 2,
    court_rate: last?.court_rate ?? 0,
    balls: last?.balls ?? 0,
    prizes: last?.prizes ?? 0,
    photo: last?.photo ?? 0,
    food: last?.food ?? 0,
    other: last?.other ?? 0,
    sponsor: 0,
  }
}

const toDraft = (p: Plan) =>
  Object.fromEntries(
    AMOUNTS.map(([key]) => [key, String(PLAIN.has(key) ? p[key] : p[key] / 100)]),
  ) as Draft

const LIMIT: Partial<Record<keyof Plan, number>> = { players: 500, courts: 100, hours: 100 }

function toNumber(key: keyof Plan, text: string): number | null {
  const clean = text.replace(/\s/g, '').replace(',', '.') || '0'
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null
  const n = Number(clean)
  if (n > (LIMIT[key] ?? 1_000_000) || (WHOLE.has(key) && !Number.isInteger(n))) return null
  return PLAIN.has(key) ? n : Math.round(n * 100)
}

export function PlanTab({ t }: { t: TournamentDetail }) {
  const [draft, setDraft] = useState<Draft>(() => toDraft(startPlan(t)))
  const [savedText, setSavedText] = useState<string | null>(t.plan ? JSON.stringify(draft) : null)
  const parsed = AMOUNTS.map(([key]) => [key, toNumber(key, draft[key])] as const)
  const valid = parsed.every(([, v]) => v !== null)
  const plan = Object.fromEntries(parsed.map(([key, v]) => [key, v ?? 0])) as unknown as Plan
  const text = JSON.stringify(draft)
  const save = useSave(() => acc.savePlan(t.id, plan), () => setSavedText(text))

  const cost = planCost(plan)
  const profit = plan.price * plan.players + plan.sponsor - cost
  const toZero = plan.price > 0 ? Math.max(0, Math.ceil((cost - plan.sponsor) / plan.price)) : null
  const seats = Math.max(plan.players, t.players, 1)
  const missing = toZero === null ? 0 : toZero - t.players
  const locked = Boolean(t.closed_at)

  const counts = [...new Set([plan.players - 6, plan.players - 4, plan.players - 2, plan.players])].filter((n) => n > 0)
  const step = plan.price >= 10_000 ? 3000 : 1000
  const prices = [plan.price - step, plan.price, plan.price + step].filter((p) => p > 0)

  return (
    <div className="acc-cols acc-cols-even">
      <Card title="Что планируем">
        <div className="acc-fields">
          {AMOUNTS.map(([key, label]) => (
            <Field
              key={key}
              label={label}
              inputMode="decimal"
              autoComplete="off"
              disabled={locked}
              value={draft[key]}
              onFocus={(e) => e.target.select()}
              onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
              hint={toNumber(key, draft[key]) === null ? 'Проверьте число' : undefined}
            />
          ))}
        </div>
        <p className="acc-muted acc-small">
          Смета помогает прикинуть цену. Взнос и запись в самом турнире она не меняет, в кассу ничего не добавляет.
        </p>
        <ErrorNote error={save.error} />
        {!locked && (
          <Button variant="primary" disabled={!valid || save.isPending || savedText === text} onClick={() => save.mutate(undefined)}>
            {savedText === text ? 'Смета сохранена' : 'Сохранить смету'}
          </Button>
        )}
      </Card>
      <div className="acc-stack">
        <Card>
          <div className="acc-kpi acc-kpi-hero">
            <span className="acc-muted">Прибыль, если придут {plan.players}</span>
            <strong>{aed(profit, true)}</strong>
            <small>
              Расходы {aed(cost)}
              {plan.players > 0 && `, на игрока ${aed(Math.round(cost / plan.players / 100) * 100)}`}
            </small>
          </div>
        </Card>
        {cost > 0 && (
          <Card title="Когда окупится">
            {toZero === null ? <p className="acc-muted">Укажите взнос, чтобы посчитать.</p> : (
              <>
                <p className="acc-big"><b>{toZero}</b> {toZero === 1 ? 'игрок нужен' : 'игроков нужно'}, чтобы выйти в ноль</p>
                <Progress value={t.players} max={seats} mark={toZero} />
                <p className="acc-text">
                  {toZero > plan.players
                    ? 'Даже при полном составе турнир в минусе. Поднимите взнос или сократите расходы.'
                    : missing > 0
                      ? `Записались ${t.players}. До нуля не хватает: ${missing}.`
                      : `Записались ${t.players}, турнир уже окупается.`}
                </p>
              </>
            )}
          </Card>
        )}
        {plan.price > 0 && counts.length > 0 && (
          <Card title="Прибыль при разном взносе" aside={<span className="acc-muted">в AED</span>}>
            <table className="acc-table">
              <thead>
                <tr>
                  <th scope="col">Придёт</th>
                  {prices.map((p) => <th key={p} scope="col" className="n">{aed(p)}</th>)}
                </tr>
              </thead>
              <tbody>
                {counts.map((n) => (
                  <tr key={n}>
                    <th scope="row">{n}</th>
                    {prices.map((p) => {
                      const value = p * n + plan.sponsor - cost
                      return <td key={p} className={clsx('n', value < 0 && 'acc-warn')}>{money(value, true)}</td>
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>
    </div>
  )
}
