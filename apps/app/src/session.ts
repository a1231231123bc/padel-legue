// Session store — persists the JWT pair + user in localStorage and keeps the
// api client's Authorization header in sync. Non-React so both api and pages
// can use it without context plumbing.

import { api, setAccessToken, type AuthUser, type TokenPair } from './api'

const KEY = 'padel_session'

type Stored = { tokens: TokenPair; user: AuthUser }

function load(): Stored | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) || 'null')
  } catch {
    return null
  }
}

function save(s: Stored | null) {
  if (s) localStorage.setItem(KEY, JSON.stringify(s))
  else localStorage.removeItem(KEY)
}

let current = load()
if (current) setAccessToken(current.tokens.access_token)

export function currentUser(): AuthUser | null {
  return current?.user ?? null
}

export async function login(provider: string, credential: string): Promise<AuthUser> {
  const res = await api.login(provider, credential)
  current = { tokens: res.tokens, user: res.user }
  save(current)
  setAccessToken(res.tokens.access_token)
  return res.user
}

export function logout() {
  current = null
  save(null)
  setAccessToken(null)
}
