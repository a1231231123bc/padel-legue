import { useEffect, useState } from 'react'
import { api, type AuthUser } from '../api'
import * as session from '../session'
import { platform } from '../platform'

// Login screen — auth groundwork is in place, real OAuth providers are wired
// later. Apple/Google/VK render as disabled ("скоро"); guest (dev) login mints
// a real JWT so the rest of the app already runs on session tokens.

const PROVIDER_META: Record<string, { label: string; icon: string }> = {
  apple: { label: 'Apple', icon: '' },
  google: { label: 'Google', icon: 'G' },
  vk: { label: 'VK', icon: 'ВК' },
}

export function Login({ onAuthed }: { onAuthed: (u: AuthUser) => void }) {
  const [providers, setProviders] = useState<Record<string, boolean>>({})
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.providers().then(setProviders).catch(() => {})
  }, [])

  async function guest() {
    setBusy(true)
    setErr(null)
    try {
      platform.haptic()
      const u = await session.login('dev', '1')
      onAuthed(u)
    } catch (e) {
      setErr(String(e))
      setBusy(false)
    }
  }

  const oauth = ['apple', 'google', 'vk']

  return (
    <div className="app">
      <div className="login-hero">
        <div className="login-emoji">🎾</div>
        <h1>Padel League</h1>
        <p className="muted">Лиги, сезоны и рейтинги в одном приложении</p>
      </div>

      <div className="login-buttons">
        {oauth.map((p) => {
          const enabled = providers[p]
          return (
            <button key={p} className="oauth-btn" disabled={!enabled}>
              <span className="oauth-icon">{PROVIDER_META[p].icon || '🔑'}</span>
              <span>Войти через {PROVIDER_META[p].label}</span>
              {!enabled && <span className="soon">скоро</span>}
            </button>
          )
        })}

        <div className="divider"><span>или</span></div>

        <button className="guest-btn" onClick={guest} disabled={busy}>
          {busy ? 'Входим…' : 'Продолжить как гость'}
        </button>
        {err && <div className="muted" style={{ marginTop: 12 }}>{err}</div>}
      </div>

      <p className="login-foot muted">
        Вход через Apple / Google / VK появится в следующем релизе.
      </p>
    </div>
  )
}
