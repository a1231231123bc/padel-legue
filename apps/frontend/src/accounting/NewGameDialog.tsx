import { useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { isPaymentLink, linkFrom } from '@/lib/paymentLink'
import { acc, day, plural } from './api'
import type { GameFormat, GameSettings, Level } from './api'
import { Button, Check, Chips, Dialog, ErrorNote, Field, Loading, useSave } from './ui'

const FORMATS: [GameFormat, string][] = [
  ['americano', 'Американо'],
  ['mexicano', 'Мексикано'],
  ['king_of_court', 'Король корта'],
  ['round_robin', 'Круговой'],
]
const LEVELS: Level[] = ['D-', 'D', 'D+', 'C-', 'C', 'C+']
const WEEKDAYS = ['Вс', 'Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб']
const MAX_GAMES = 30

const parse = (iso: string) => new Date(`${iso}T00:00:00Z`)

/** `count` dates from `first` on that fall on the chosen weekdays. */
function seriesDates(first: string, count: number, weekdays: number[]): string[] {
  const start = parse(first)
  if (!first || Number.isNaN(start.getTime())) return []
  if (count === 1) return [first]
  if (!weekdays.length) return []
  const dates: string[] = []
  for (const d = start; dates.length < count; d.setUTCDate(d.getUTCDate() + 1)) {
    if (weekdays.includes(d.getUTCDay())) dates.push(d.toISOString().slice(0, 10))
  }
  return dates
}

const DEFAULTS: GameSettings = {
  format: 'americano',
  start_time: '19:00',
  venue_name: '',
  courts_count: 4,
  min_level: 'D-',
  max_level: 'C+',
  price_aed: 0,
  mixed_pairs: false,
  score_entry: 'participants',
  ziina_account: null,
}

export function NewGameDialog(props: {
  today: string
  onClose: () => void
  onCreated: (ids: number[]) => void
}) {
  // Games rarely differ much, so the form starts from the last one.
  const last = useQuery({ queryKey: ['acc', 'last-game'], queryFn: acc.lastGame, staleTime: 0, gcTime: 0 })
  return (
    <Dialog title="Новая игра" onClose={props.onClose}>
      {last.isPending ? <Loading /> : <Form {...props} initial={last.data ?? DEFAULTS} />}
    </Dialog>
  )
}

function Form({ initial, today, onCreated }: {
  initial: GameSettings
  today: string
  onCreated: (ids: number[]) => void
}) {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [format, setFormat] = useState<GameFormat>(
    FORMATS.find(([key]) => key === initial.format)?.[0] ?? 'americano',
  )
  const [first, setFirst] = useState('')
  const [count, setCount] = useState('1')
  const [weekdays, setWeekdays] = useState<number[]>([])
  const [time, setTime] = useState(initial.start_time)
  const [venue, setVenue] = useState(initial.venue_name)
  const [courts, setCourts] = useState(String(initial.courts_count))
  const [price, setPrice] = useState(initial.price_aed ? String(initial.price_aed) : '')
  const [min, setMin] = useState<Level>(initial.min_level)
  const [max, setMax] = useState<Level>(initial.max_level)
  const [mixed, setMixed] = useState(initial.mixed_pairs)
  const [score, setScore] = useState(initial.score_entry)
  const accounts = useQuery({ queryKey: ['acc', 'ziina'], queryFn: acc.ziinaAccounts })
  const [chosenZiina, setZiina] = useState(String(initial.ziina_account ?? 1))
  const several = (accounts.data?.length ?? 0) > 1
  const ziina = accounts.data?.find((a) => String(a.no) === chosenZiina) ?? accounts.data?.[0]
  const [link, setLink] = useState('')
  const links = useQuery({ queryKey: ['acc', 'payment-links'], queryFn: acc.paymentLinks })
  const [open, setOpen] = useState(false)

  const whole = (text: string, limit: number) =>
    /^\d+$/.test(text.trim()) && Number(text) >= 1 && Number(text) <= limit ? Number(text) : null
  const games = whole(count, MAX_GAMES)
  const courtsCount = whole(courts, 12)
  const priceAed = whole(price, 100_000)
  // Until a day is picked, the series repeats on the first game's weekday.
  const chosen = weekdays.length ? weekdays : first ? [parse(first).getUTCDay()] : []
  const dates = games ? seriesDates(first, games, chosen) : []
  const levelsOk = LEVELS.indexOf(min) <= LEVELS.indexOf(max)
  const valid = Boolean(
    title.trim() && dates.length && dates[0] >= today && time && venue.trim() && courtsCount && priceAed && levelsOk
    && (!link || isPaymentLink(link)),
  )

  const save = useSave(
    () =>
      acc.createGames({
        title: title.trim(),
        description: description.trim() || null,
        format,
        dates,
        start_time: time.slice(0, 5),
        venue_name: venue.trim(),
        courts_count: courtsCount ?? 0,
        price_aed: priceAed ?? 0,
        min_level: min,
        max_level: max,
        mixed_pairs: mixed,
        score_entry: score,
        ziina_account: several && ziina ? ziina.no : null,
        payment_link: link,
        open_registration: open,
      }),
    onCreated,
  )
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (valid && !save.isPending) save.mutate(undefined)
  }
  const toggleDay = (d: number) =>
    setWeekdays(chosen.includes(d) ? chosen.filter((x) => x !== d) : [...chosen, d])

  const level = (label: string, id: string, value: Level, set: (l: Level) => void) => (
    <div className="acc-field">
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => set(e.target.value as Level)}>
        {LEVELS.map((l) => <option key={l}>{l}</option>)}
      </select>
    </div>
  )

  return (
    <form className="acc-form" onSubmit={submit}>
      <Field label="Название" maxLength={200} value={title} placeholder="Например, Игра по средам" onChange={(e) => setTitle(e.target.value)} />
      <Chips label="Формат" value={format} options={FORMATS} onChange={setFormat} />
      <div className="acc-fields">
        <Field
          label={games && games > 1 ? 'Дата первой игры' : 'Дата'}
          type="date"
          min={today}
          value={first}
          onChange={(e) => setFirst(e.target.value)}
          hint={first && first < today ? 'Эта дата уже прошла' : undefined}
        />
        <Field label="Начало" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
        <Field
          label="Сколько игр создать"
          inputMode="numeric"
          value={count}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setCount(e.target.value)}
          hint={count && !games ? `От 1 до ${MAX_GAMES}` : undefined}
        />
      </div>
      {games !== null && games > 1 && first && (
        <>
          <div className="acc-chips" role="group" aria-label="По каким дням">
            {[1, 2, 3, 4, 5, 6, 0].map((d) => (
              <button key={d} type="button" aria-pressed={chosen.includes(d)} onClick={() => toggleDay(d)}>{WEEKDAYS[d]}</button>
            ))}
          </div>
          <p className="acc-dates">
            {dates.map((d) => `${WEEKDAYS[parse(d).getUTCDay()].toLowerCase()} ${day(d)}`).join(', ')}
          </p>
        </>
      )}
      <Field label="Где играем" maxLength={200} value={venue} placeholder="Название клуба" onChange={(e) => setVenue(e.target.value)} />
      <div className="acc-fields">
        <Field
          label={courtsCount ? `Кортов, мест будет ${courtsCount * 4}` : 'Кортов'}
          inputMode="numeric"
          value={courts}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setCourts(e.target.value)}
          hint={courts && !courtsCount ? 'От 1 до 12' : undefined}
        />
        <Field
          label="Взнос с игрока, AED"
          inputMode="numeric"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          hint={price && !priceAed ? 'Целое число больше нуля' : undefined}
        />
      </div>
      <Field
        label="Ссылка на оплату, если есть"
        inputMode="url"
        autoComplete="off"
        placeholder="https://pay.ziina.com/…"
        value={link}
        onChange={(e) => setLink(linkFrom(e.target.value))}
        hint={!link ? undefined : isPaymentLink(link) ? 'Сумма в ссылке должна совпадать со взносом' : 'Нужна ссылка Ziina, например https://pay.ziina.com/…'}
      />
      {(links.data?.length ?? 0) > 0 && (
        <Chips
          label="Недавние ссылки"
          value={link}
          options={(links.data ?? []).map((l): [string, string] => [l.link, l.price_aed ? `${l.title}, ${l.price_aed} AED` : l.title])}
          onChange={setLink}
        />
      )}
      {several && ziina && (
        <Chips
          label="Куда приходит оплата картой"
          value={String(ziina.no)}
          options={(accounts.data ?? []).map((a): [string, string] => [String(a.no), a.title])}
          onChange={setZiina}
        />
      )}
      <div className="acc-fields">
        {level('Уровень от', 'acc-min', min, setMin)}
        {level('Уровень до', 'acc-max', max, setMax)}
      </div>
      {!levelsOk && <p className="acc-error">Уровень «от» не может быть выше уровня «до».</p>}
      <Chips
        label="Кто вносит счёт"
        value={score}
        options={[['participants', 'Счёт вносят игроки'], ['organizer', 'Только организатор']]}
        onChange={setScore}
      />
      <Field label="Описание, если нужно" maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} />
      <Check label="Микс-пары: в каждой паре девушка и парень" checked={mixed} onChange={setMixed} />
      <Check label="Сразу открыть запись игрокам" checked={open} onChange={setOpen} />
      <p className="acc-dates">
        {open
          ? `Если к вам привязан чат группы, бот отправит туда ${plural(dates.length || 1, 'объявление', 'объявления', 'объявлений')}.`
          : 'Без этого создадутся черновики: запись откроете потом у каждой игры.'}
      </p>
      <ErrorNote error={save.error} />
      <Button type="submit" variant="primary" disabled={!valid || save.isPending}>
        {save.isPending ? 'Создаём…' : dates.length > 1 ? `Создать ${plural(dates.length, 'игру', 'игры', 'игр')}` : 'Создать игру'}
      </Button>
    </form>
  )
}
