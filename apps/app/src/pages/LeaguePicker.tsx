import { useEffect, useState } from 'react'
import { api, type AuthUser, type League } from '../api'
import { platform } from '../platform'

export function LeaguePicker({
  user,
  onLogout,
  onPick,
}: {
  user: AuthUser
  onLogout: () => void
  onPick: (l: League) => void
}) {
  const [leagues, setLeagues] = useState<League[] | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.leagues().then(setLeagues).catch((e) => setErr(String(e)))
  }, [])

  return (
    <div className="app">
      <div className="topbar">
        <div className="grow">
          <h1>🎾 Padel League</h1>
          <div className="sub">Выберите лигу</div>
        </div>
        <button className="ghost-btn" onClick={onLogout} title={user.first_name}>
          {user.first_name} · выйти
        </button>
      </div>

      {err && <div className="center muted">Не удалось загрузить лиги.<br />{err}</div>}
      {!leagues && !err && <div className="center muted">Загрузка…</div>}
      {leagues?.length === 0 && <div className="center muted">Публичных лиг пока нет.</div>}

      {leagues?.map((l) => (
        <div
          key={l.id}
          className="card"
          onClick={() => {
            platform.haptic()
            onPick(l)
          }}
        >
          <div className="dot" style={{ background: (l.branding?.primary as string) || 'var(--surface-2)' }}>
            {l.branding?.emoji || '🏆'}
          </div>
          <div className="grow">
            <h3>{l.name}</h3>
            <p>{l.sport} · {l.currency}{l.description ? ` · ${l.description}` : ''}</p>
          </div>
          <span className="chev">›</span>
        </div>
      ))}
    </div>
  )
}
