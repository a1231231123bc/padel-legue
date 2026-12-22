import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { acc, day } from './api'
import type { AssistantConnection } from './api'
import { Button, Card, Confirm, Loading, useSave } from './ui'

const EXAMPLES = [
  'Создай 10 игр: каждый вторник в 19:00, американо, 2 корта, 120 AED',
  'Открой запись на все игры следующей недели',
  'Кто записался на пятницу и сколько мест осталось?',
]

export function AssistantPage() {
  const query = useQuery({ queryKey: ['acc', 'assistant'], queryFn: acc.assistant })
  const [removing, setRemoving] = useState<AssistantConnection | null>(null)
  const [copied, setCopied] = useState(false)
  const disconnect = useSave(acc.disconnectAssistant, () => setRemoving(null))
  const data = query.data
  if (!data) return <Loading error={query.error} retry={() => void query.refetch()} />

  const copy = () => void navigator.clipboard.writeText(data.url).then(() => setCopied(true), () => undefined)

  return (
    <>
      <header className="acc-head"><h1>ИИ-ассистент</h1></header>
      <Card title="Адрес для подключения">
        <p className="acc-text">
          Подключите свой Claude или ChatGPT и управляйте играми словами: текстом или голосом.
        </p>
        <div className="acc-copy">
          <code>{data.url}</code>
          <Button variant="primary" onClick={copy}>{copied ? 'Скопировано' : 'Скопировать'}</Button>
        </div>
      </Card>
      <div className="acc-cols acc-cols-even">
        <Card title="Claude">
          <ol className="acc-guide">
            <li>
              Откройте в браузере <a href="https://claude.ai/customize/connectors" target="_blank" rel="noreferrer">настройки коннекторов</a>.
            </li>
            <li>Нажмите «Add», затем «Add custom connector», и вставьте адрес.</li>
            <li>Войдите через Telegram и нажмите «Разрешить».</li>
          </ol>
          <p className="acc-muted">Подходит любой тариф, на бесплатном доступен один такой коннектор.</p>
        </Card>
        <Card title="ChatGPT">
          <ol className="acc-guide">
            <li>
              Откройте в браузере <a href="https://chatgpt.com/plugins" target="_blank" rel="noreferrer">раздел Plugins</a>.
            </li>
            <li>Нажмите «+», затем «Add custom MCP server», вставьте адрес и выберите OAuth.</li>
            <li>Войдите через Telegram и нажмите «Разрешить».</li>
          </ol>
          <p className="acc-muted">
            Создавать и менять игры можно на тарифах Business, Enterprise и Edu, только в браузере. На Pro ассистент может только смотреть.
          </p>
        </Card>
      </div>
      <Card title="Что можно сказать">
        <ul className="acc-guide">{EXAMPLES.map((text) => <li key={text}>«{text}»</li>)}</ul>
        <p className="acc-muted">
          Новые игры появляются как черновики. Игроки увидят их, когда вы попросите открыть запись.
        </p>
      </Card>
      <Card title="Ваши подключения">
        {data.connections.length ? (
          <ul className="acc-list">
            {data.connections.map((c) => (
              <li key={c.id}>
                <span className="acc-list-text">
                  <b>{c.name}</b>
                  <small>
                    Подключён {day(c.created_at, true)}
                    {c.last_used_at && `, последний раз работал ${day(c.last_used_at, true)}`}
                  </small>
                </span>
                <Button onClick={() => setRemoving(c)}>Отключить</Button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="acc-muted">Пока ничего не подключено.</p>
        )}
      </Card>
      {removing && (
        <Confirm
          title={`Отключить ${removing.name}?`}
          text="Ассистент сразу потеряет доступ к играм. Подключить его снова можно в любой момент."
          action="Отключить"
          busy={disconnect.isPending}
          error={disconnect.error}
          onConfirm={() => disconnect.mutate(removing.id)}
          onClose={() => setRemoving(null)}
        />
      )}
    </>
  )
}
