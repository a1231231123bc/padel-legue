import { useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { acc } from './api'
import { Button, ErrorNote } from './ui'

export function LoginPage() {
  const client = useQueryClient()
  const start = useMutation({
    mutationFn: acc.startLogin,
    onMutate: () => client.removeQueries({ queryKey: ['acc-login'] }),
  })
  const login = start.data
  const poll = useQuery({
    queryKey: ['acc-login', login?.url],
    queryFn: acc.loginStatus,
    enabled: Boolean(login),
    staleTime: 0,
    refetchOnWindowFocus: 'always',
    refetchInterval: (q) => (!q.state.data || q.state.data.status === 'pending' ? 2000 : false),
  })
  const status = login ? (poll.data?.status ?? 'pending') : null

  useEffect(() => {
    if (status === 'approved') void client.resetQueries({ queryKey: ['acc', 'me'] })
  }, [status, client])

  return (
    <div className="acc acc-center">
      <div className="acc-login">
        <img src={`${import.meta.env.BASE_URL}bloom/bloom-logo.svg`} alt="" width={88} height={88} />
        <h1>Бухгалтерия Bloom Padel</h1>
        {login && status === 'pending' ? (
          <>
            <p className="acc-text">Откройте бота, нажмите «Старт» и выберите это число:</p>
            <strong className="acc-code" aria-label={`Число ${login.code}`}>{login.code}</strong>
            <a className="acc-btn acc-btn-primary" href={login.url} target="_blank" rel="noreferrer">
              Открыть бота в Telegram
            </a>
            <p className="acc-muted" role="status">Ждём подтверждения. Потом вернитесь сюда, страница откроется сама.</p>
          </>
        ) : status === 'approved' ? (
          <p className="acc-text" role="status">Готово, открываем…</p>
        ) : (
          <>
            <p className="acc-text">
              {status === 'denied'
                ? 'Вход не подтверждён. Проверьте, что выбираете число с этой страницы и входите аккаунтом администратора.'
                : status === 'expired'
                  ? 'Время на вход вышло. Начните ещё раз.'
                  : 'Вход для администраторов. Подтвердите его в Telegram, пароль не нужен.'}
            </p>
            <Button variant="primary" disabled={start.isPending} onClick={() => start.mutate()}>
              Войти через Telegram
            </Button>
            <ErrorNote error={start.error} />
          </>
        )}
      </div>
    </div>
  )
}
