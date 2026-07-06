// API client for the FastAPI backend (proxied via Vite at /api).
//
// The app now runs on our own JWT session: `/auth/login` returns tokens, and
// every request sends `Authorization: Bearer <access>`. The active league is
// passed per-request via `X-League-Id`. OAuth providers are stubbed on the
// backend — dev login is the working method for now.

export type League = {
  id: number
  slug: string
  name: string
  description?: string | null
  sport: string
  currency: string
  status: string
  is_public: boolean
  branding: Record<string, any>
}

export type Season = {
  id: number
  league_id: number
  name: string
  status: string
  points_rules: Record<string, any>
}
export type Division = {
  id: number
  season_id: number
  name: string
  tier: number
  promote_count: number
  relegate_count: number
}
export type SeasonDetail = Season & { divisions: Division[] }
export type Standing = {
  division_id: number
  membership_id: number
  played: number
  won: number
  points: number
  rank: number | null
}
export type AuthUser = {
  id: number
  first_name: string
  last_name?: string | null
  username?: string | null
  photo_url?: string | null
}
export type TokenPair = { access_token: string; refresh_token?: string; token_type: string }
export type LoginResponse = { tokens: TokenPair; user: AuthUser }

// ── auth header holder (set by session.ts) ─────────────────────
let accessToken: string | null = null
export function setAccessToken(t: string | null) {
  accessToken = t
}

function authHeaders(leagueId?: number): Record<string, string> {
  const h: Record<string, string> = {}
  if (accessToken) h['Authorization'] = `Bearer ${accessToken}`
  if (leagueId != null) h['X-League-Id'] = String(leagueId)
  return h
}

async function req<T>(method: string, path: string, body?: unknown, leagueId?: number): Promise<T> {
  const headers = authHeaders(leagueId)
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText} on ${path}`)
  return res.json() as Promise<T>
}

export const api = {
  // auth
  providers: () => req<Record<string, boolean>>('GET', '/auth/providers'),
  login: (provider: string, credential: string) =>
    req<LoginResponse>('POST', '/auth/login', { provider, credential }),
  me: () => req<AuthUser>('GET', '/auth/me'),

  // leagues / seasons
  leagues: () => req<League[]>('GET', '/leagues'),
  seasons: (leagueId: number) => req<Season[]>('GET', '/seasons', undefined, leagueId),
  season: (leagueId: number, seasonId: number) =>
    req<SeasonDetail>('GET', `/seasons/${seasonId}`, undefined, leagueId),
  standings: (leagueId: number, divisionId: number) =>
    req<Standing[]>('GET', `/seasons/divisions/${divisionId}/standings`, undefined, leagueId),
}
