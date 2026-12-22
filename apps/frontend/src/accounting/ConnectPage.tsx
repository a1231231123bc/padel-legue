import { useMutation, useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { acc, errorText, httpStatus } from './api'
import type { Me } from './api'
import { Button, ErrorNote, Loading } from './ui'

/** An AI assistant sent the admin here to ask for access (OAuth consent). */
export function ConnectPage({ me }: { me: Me }) {
  const request = useSearchParams()[0].get('request') ?? ''
  const query = useQuery({
    queryKey: ['acc', 'connect', request],
    queryFn: () => acc.connectRequest(request),
    retry: false,
  })
  const answer = useMutation({
    mutationFn: (allow: boolean) => acc.answerConnect(request, allow),
    onSuccess: (r) => window.location.assign(r.redirect),
  })
  const busy = answer.isPending || answer.isSuccess
  const app = query.data

  return (
    <div className="acc acc-center">
      <div className="acc-login">
        <img src={`${import.meta.env.BASE_URL}bloom/bloom-logo.svg`} alt="" width={88} height={88} />
        {app ? (
          <>
            <h1>Подключить {app.name || app.site}?</h1>
            <p className="acc-text">
              Вы вошли как {me.name}. Ассистент сможет от вашего имени создавать, менять и отменять игры,
              записывать игроков, вносить счёт и отправлять анонсы. К бухгалтерии и правам администраторов
              доступа у него не будет.
            </p>
            <p className="acc-note">
              После ответа вы вернётесь на <b>{app.site}</b>. Разрешайте, только если вы сами начали подключение.
            </p>
            <Button variant="primary" disabled={busy} onClick={() => answer.mutate(true)}>Разрешить</Button>
            <Button disabled={busy} onClick={() => answer.mutate(false)}>Не разрешать</Button>
            <ErrorNote error={answer.error} />
          </>
        ) : httpStatus(query.error) ? (
          <>
            <h1>Не получилось подключить</h1>
            <p className="acc-text">{errorText(query.error)}</p>
          </>
        ) : (
          <Loading error={query.error} retry={() => void query.refetch()} />
        )}
      </div>
    </div>
  )
}
