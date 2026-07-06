import { useEffect, useState } from 'react'
import { api, type League, type Season } from '../api'
import { platform } from '../platform'

const STATUS_RU: Record<string, string> = {
  upcoming: 'Скоро',
  active: 'Идёт',
  finished: 'Завершён',
}

export function LeagueHome({
  league,
  onBack,
  onSeason,
}: {
  league: League
  onBack: () => void
  onSeason: (s: Season) => void
}) {
  const [seasons, setSeasons] = useState<Season[] | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.seasons(league.id).then(setSeasons).catch((e) => setErr(String(e)))
  }, [league.id])

  return (
    <div className="app">
      <div className="topbar">
        <button className="back" onClick={onBack}>‹</button>
        <div>
          <h1>{league.name}</h1>
          <div className="sub">Лига · {league.currency}</div>
        </div>
      </div>

      <div className="hero">
        <div className="emoji">{league.branding?.emoji || '🏆'}</div>
        <h2>{league.name}</h2>
        <div className="meta">{league.description || 'Падел-лига'}</div>
      </div>

      <div className="section-title">Сезоны</div>
      {err && <div className="center muted">Ошибка загрузки сезонов.<br />{err}</div>}
      {!seasons && !err && <div className="center muted">Загрузка…</div>}
      {seasons?.length === 0 && <div className="center muted">Сезонов пока нет.</div>}

      {seasons?.map((s) => (
        <div key={s.id} className="card" onClick={() => { platform.haptic(); onSeason(s) }}>
          <div className="dot">📅</div>
          <div className="grow">
            <h3>{s.name}</h3>
            <p><span className={`pill ${s.status === 'active' ? 'brand' : ''}`}>{STATUS_RU[s.status] || s.status}</span></p>
          </div>
          <span className="chev">›</span>
        </div>
      ))}
    </div>
  )
}
