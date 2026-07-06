import { useEffect, useState } from 'react'
import { api, type Division, type League, type Season, type SeasonDetail, type Standing } from '../api'

export function SeasonView({
  league,
  season,
  onBack,
}: {
  league: League
  season: Season
  onBack: () => void
}) {
  const [detail, setDetail] = useState<SeasonDetail | null>(null)
  const [standings, setStandings] = useState<Record<number, Standing[]>>({})
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api
      .season(league.id, season.id)
      .then(async (d) => {
        setDetail(d)
        const all: Record<number, Standing[]> = {}
        for (const div of d.divisions) {
          all[div.id] = await api.standings(league.id, div.id)
        }
        setStandings(all)
      })
      .catch((e) => setErr(String(e)))
  }, [league.id, season.id])

  return (
    <div className="app">
      <div className="topbar">
        <button className="back" onClick={onBack}>‹</button>
        <div>
          <h1>{season.name}</h1>
          <div className="sub">{league.name}</div>
        </div>
      </div>

      {err && <div className="center muted">Ошибка.<br />{err}</div>}
      {!detail && !err && <div className="center muted">Загрузка…</div>}
      {detail?.divisions.length === 0 && <div className="center muted">В сезоне ещё нет дивизионов.</div>}

      {detail?.divisions.map((div) => (
        <DivisionTable key={div.id} division={div} rows={standings[div.id] || []} />
      ))}
    </div>
  )
}

function DivisionTable({ division, rows }: { division: Division; rows: Standing[] }) {
  const relegateFrom = rows.length - division.relegate_count
  return (
    <>
      <div className="section-title">
        {division.name} · дивизион {division.tier}
      </div>
      {rows.length === 0 ? (
        <div className="muted" style={{ padding: '8px 4px' }}>Нет сыгранных матчдэев.</div>
      ) : (
        <>
          <table className="standings">
            <thead>
              <tr>
                <th className="num">#</th>
                <th>Игрок</th>
                <th className="num">И</th>
                <th className="num">В</th>
                <th className="num">Очки</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => {
                const promote = division.promote_count > 0 && i < division.promote_count
                const relegate = division.relegate_count > 0 && i >= relegateFrom
                return (
                  <tr key={r.membership_id} className={promote ? 'promote' : relegate ? 'relegate' : ''}>
                    <td className="num">
                      <span className={`rank ${r.rank === 1 ? 'top' : ''}`}>{r.rank ?? '—'}</span>
                    </td>
                    <td>Участник #{r.membership_id}</td>
                    <td className="num">{r.played}</td>
                    <td className="num">{r.won}</td>
                    <td className="num"><b>{r.points}</b></td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {(division.promote_count > 0 || division.relegate_count > 0) && (
            <div className="legend">
              {division.promote_count > 0 && <span><span className="k" style={{ background: 'var(--brand)' }} />повышение</span>}
              {division.relegate_count > 0 && <span><span className="k" style={{ background: '#ef4444' }} />вылет</span>}
            </div>
          )}
        </>
      )}
    </>
  )
}
