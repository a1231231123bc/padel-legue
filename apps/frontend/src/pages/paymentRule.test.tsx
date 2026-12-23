/**
 * Pavel's hard rule (23 Dec 2026): in a paid game with a payment link a player
 * can always pay BOTH in cash on site and by the link.
 *
 * If a test here fails, a payment option has disappeared from the app. Bring
 * the option back; do not change the test without Pavel's word.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import type { Lang } from '@/i18n'
import { useLang } from '@/i18n'
import { api } from '@/lib/apiClient'
import { TournamentDetailPage } from './TournamentDetailPage'

const LINK = 'https://pay.ziina.com/Bloompadelcup/test'
const ME = { id: 1, first_name: 'Анна', last_name: null, username: null, photo_url: null, level: 'C', rating: 3.7, role: 'user', gender: 'female', is_active: true }
const ADMIN = { ...ME, id: 2, first_name: 'Мария' }

const WORDS = {
  ru: {
    open: 'Записаться', joinLink: 'Записаться, оплачу по ссылке', joinCash: 'Записаться, оплачу наличными',
    joinOnSite: 'Записаться, оплачу на месте', link: 'Оплатить по ссылке', cash: 'Наличными на месте',
    onlyCash: /наличными на месте/i,
  },
  en: {
    open: 'Sign up', joinLink: "Register, I'll pay by the link", joinCash: "Register, I'll pay in cash",
    joinOnSite: "Register, I'll pay on site", link: 'Pay by the link', cash: 'Cash on site',
    onlyCash: /cash on site/i,
  },
}

let posts: string[]

function open(over: { status?: string; link?: string | null; balance?: number; mine?: object | null } = {}) {
  const mine = over.mine && { id: 10, user: ME, partner: null, seed: null, status: 'confirmed', paid: false, payment_review: false, pays_cash: false, ...over.mine }
  const game = {
    id: 14, title: 'Игра', description: null, format: 'americano', status: over.status ?? 'registration',
    date: '2099-01-10', start_time: '18:45:00', venue_name: 'Padel Park', courts_count: 2, court_numbers: null,
    min_level: 'D-', max_level: 'C+', format_settings: { participation_price_aed: 150 },
    payment_link: over.link === undefined ? LINK : over.link,
    refund_deadline_hours: 5, refund_until: null, level_groups: [], max_participants: 8, entry_code: 'ABCD1234',
    announced: true, organizer: ADMIN, participant_count: mine ? 1 : 0, waitlist_count: 0,
    created_at: '2026-12-23T00:00:00Z', participants: mine ? [mine] : [], matches: [], leaderboard: [],
  }
  api.defaults.adapter = async (config) => {
    const url = config.url ?? ''
    if (config.method === 'post') posts.push(url)
    const balance = over.balance ?? 0
    const data = config.method === 'post' ? (url.includes('/payments/') ? { text: 'ok' } : game)
      : url.startsWith('/tournaments/14') ? game
        : url === '/users/me' ? ME
          : url.includes('wallet') ? { balance, balance_display: `${balance / 100} AED`, transactions: [] }
            : null
    // The rest (courts, rules, whatever comes later) just fails to load:
    // paying must not depend on it.
    if (!data) throw new Error(`not in this test: ${url}`)
    return { data, status: 200, statusText: 'OK', headers: {}, config }
  }
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={['/tournaments/14']}>
        <Routes><Route path="/tournaments/:id" element={<TournamentDetailPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const button = (name: string) => screen.findByRole('button', { name })

async function expectLink(name: string) {
  const link = await screen.findByRole('link', { name })
  expect(link.getAttribute('href')).toBe(LINK)
}

beforeEach(() => {
  posts = []
  vi.stubGlobal('alert', vi.fn())
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe.each<Lang>(['ru', 'en'])('a paid game with a payment link (%s)', (lang) => {
  const w = WORDS[lang]
  beforeEach(() => useLang.getState().setLang(lang))

  it('offers both ways when signing up', async () => {
    open()
    fireEvent.click(await button(w.open))
    expect(await button(w.joinLink)).toBeTruthy()
    fireEvent.click(await button(w.joinCash))
    await waitFor(() => expect(posts).toEqual(['/tournaments/join/ABCD1234', '/payments/pay-in-cash']))
  })

  it('signs up for the link without choosing cash', async () => {
    open()
    fireEvent.click(await button(w.open))
    fireEvent.click(await button(w.joinLink))
    await waitFor(() => expect(posts).toEqual(['/tournaments/join/ABCD1234']))
  })

  it.each(['registration', 'active', 'completed'])('offers both to a signed-up player who has not paid: %s', async (status) => {
    open({ status, mine: {} })
    await expectLink(w.link)
    fireEvent.click(await button(w.cash))
    await waitFor(() => expect(posts).toEqual(['/payments/pay-in-cash']))
  })

  it('keeps the link for a player who chose cash', async () => {
    open({ mine: { pays_cash: true } })
    await expectLink(w.link)
  })

  it('keeps both for a player with enough money on the balance', async () => {
    open({ balance: 50_000, mine: {} })
    await expectLink(w.link)
    expect(await button(w.cash)).toBeTruthy()
  })

  it('lets a player with enough money on the balance sign up and pay on site', async () => {
    open({ balance: 50_000 })
    fireEvent.click(await button(w.open))
    expect(await button(w.joinOnSite)).toBeTruthy()
  })
})

it('a paid game without a link still takes cash', async () => {
  useLang.getState().setLang('ru')
  open({ link: null })
  fireEvent.click(await button(WORDS.ru.open))
  if (import.meta.env.VITE_CARD_PAYMENTS !== 'off') {
    expect(await button(WORDS.ru.joinOnSite)).toBeTruthy()
    return
  }
  const sheet = (await screen.findByText('Запись на турнир')).closest('.payment-modal-panel') as HTMLElement
  expect(within(sheet).getByText(WORDS.ru.onlyCash)).toBeTruthy()
  expect(within(sheet).getByRole('button', { name: WORDS.ru.open })).toBeTruthy()
})
