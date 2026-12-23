/** A player with a discount sees their own price and still has both ways to pay. */
import { afterEach, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { useLang } from '@/i18n'
import { api } from '@/lib/apiClient'
import { TournamentDetailPage } from './TournamentDetailPage'

const ME = { id: 1, first_name: 'Анна', last_name: null, username: null, photo_url: null, level: 'C', rating: 3.7, role: 'user', gender: 'female', is_active: true }

function open(myPrice: number) {
  const game = {
    id: 14, title: 'Игра', description: null, format: 'americano', status: 'registration',
    date: '2099-01-10', start_time: '18:45:00', venue_name: 'Padel Park', courts_count: 2, court_numbers: null,
    min_level: 'D-', max_level: 'C+', format_settings: { participation_price_aed: 150 }, my_price_aed: myPrice,
    payment_link: 'https://pay.ziina.com/Bloompadelcup/test', refund_deadline_hours: 5, refund_until: null,
    level_groups: [], max_participants: 8, entry_code: 'ABCD1234', announced: true, organizer: { ...ME, id: 2 },
    participant_count: 1, waitlist_count: 0, created_at: '2026-12-23T00:00:00Z', matches: [], leaderboard: [],
    participants: [{ id: 10, user: ME, partner: null, seed: null, status: 'confirmed', paid: false }],
  }
  api.defaults.adapter = async (config) => {
    const url = config.url ?? ''
    const data = url.startsWith('/tournaments/14') ? game : url === '/users/me' ? ME : null
    if (!data) throw new Error(`not in this test: ${url}`)
    return { data, status: 200, statusText: 'OK', headers: {}, config }
  }
  useLang.getState().setLang('ru')
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={['/tournaments/14']}>
        <Routes><Route path="/tournaments/:id" element={<TournamentDetailPage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(cleanup)

it('shows the own price, warns about the payment page and keeps both ways to pay', async () => {
  open(130)
  expect(await screen.findByRole('link', { name: 'Оплатить по ссылке' })).toBeTruthy()
  expect(await screen.findByRole('button', { name: 'Наличными на месте' })).toBeTruthy()
  expect(screen.getAllByText('130 AED')).toHaveLength(2) // the game card and the payment block
  expect(screen.queryByText('150 AED')).toBeNull()
  expect(screen.getByText(/заплатите 130 AED наличными/)).toBeTruthy()
})

it('says nothing about a discount to everybody else', async () => {
  open(150)
  expect(await screen.findByRole('link', { name: 'Оплатить по ссылке' })).toBeTruthy()
  expect(screen.queryByText(/скидка/i)).toBeNull()
  expect(screen.getAllByText('150 AED')).toHaveLength(2)
})
