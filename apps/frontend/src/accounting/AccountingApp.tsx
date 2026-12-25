import { useEffect } from 'react'
import { Link, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { BarChart3, ChartLine, Bot, ChevronLeft, LogOut, ScrollText, Users, Wallet } from 'lucide-react'
import clsx from 'clsx'
import { getInitData } from '@/lib/apiClient'
import { initTelegram } from '@/lib/telegram'
import { acc, day, httpStatus, statusNote } from './api'
import type { Me } from './api'
import { AssistantPage } from './AssistantPage'
import { BalancesPage } from './BalancesPage'
import { CashPage } from './CashPage'
import { ConnectPage } from './ConnectPage'
import { JournalPage } from './JournalPage'
import { LoginPage } from './LoginPage'
import { OverviewPage } from './OverviewPage'
import { StatsPage } from './StatsPage'
import { TournamentPage } from './TournamentPage'
import { Button, Loading } from './ui'
import './accounting.css'

export default function AccountingApp() {
  const { pathname } = useLocation()
  const me = useQuery({
    queryKey: ['acc', 'me'],
    queryFn: acc.me,
    retry: (count, error) => !httpStatus(error) && count < 2,
  })

  useEffect(() => {
    initTelegram()
    const title = document.title
    document.title = 'Bloom Padel: бухгалтерия'
    return () => {
      document.title = title
    }
  }, [])

  const status = httpStatus(me.error)
  if (status === 401) return <LoginPage />
  if (status === 403) return <NoAccess />
  if (!me.data) {
    return (
      <div className="acc acc-center">
        <Loading error={me.error} retry={() => void me.refetch()} />
      </div>
    )
  }
  if (pathname === '/accounting/connect') return <ConnectPage me={me.data} />
  return <Shell me={me.data} />
}

function NoAccess() {
  const logout = useLogout()
  return (
    <div className="acc acc-center">
      <div className="acc-login">
        <h1>Нет доступа</h1>
        <p className="acc-text">Бухгалтерию видят только администраторы Bloom Padel.</p>
        {getInitData() ? (
          <Link className="acc-btn acc-btn-primary" to="/profile">Вернуться в приложение</Link>
        ) : (
          <Button variant="primary" onClick={logout}>Войти другим аккаунтом</Button>
        )}
      </div>
    </div>
  )
}

function useLogout() {
  const client = useQueryClient()
  return () => {
    void acc.logout().finally(() => {
      client.removeQueries({ queryKey: ['acc'], predicate: (q) => q.queryKey[1] !== 'me' })
      void client.resetQueries({ queryKey: ['acc', 'me'] })
    })
  }
}

function Shell({ me }: { me: Me }) {
  const { pathname } = useLocation()
  const logout = useLogout()
  const inTelegram = Boolean(getInitData())
  const all = useQuery({ queryKey: ['acc', 'overview', null, null], queryFn: () => acc.overview(null, null) })
  // 404 where the assistant server is switched off: no menu item then.
  const assistant = useQuery({ queryKey: ['acc', 'assistant'], queryFn: acc.assistant, retry: false })
  // The list goes newest first: show the nearest games, then the latest past ones.
  const rows = all.data?.tournaments ?? []
  const upcoming = rows.filter((t) => t.date >= me.today).slice(-4)
  const recent = [...upcoming, ...rows.filter((t) => t.date < me.today).slice(0, 4)]
  const nested = pathname.includes('/t/')

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <div className="acc">
      <aside className="acc-side">
        <div className="acc-brand">
          <img src={`${import.meta.env.BASE_URL}bloom/bloom-logo.svg`} alt="" width={52} height={52} />
          <span><b>Bloom Padel</b><small>Бухгалтерия</small></span>
        </div>
        <nav aria-label="Разделы">
          <NavLink end to="/accounting"><BarChart3 size={20} aria-hidden />Обзор</NavLink>
          <NavLink to="/accounting/cash"><Wallet size={20} aria-hidden />Касса</NavLink>
          <NavLink to="/accounting/balances"><Users size={20} aria-hidden />Балансы</NavLink>
          <NavLink to="/accounting/stats"><ChartLine size={20} aria-hidden />Статистика</NavLink>
          <NavLink to="/accounting/journal"><ScrollText size={20} aria-hidden />Журнал</NavLink>
          {assistant.data && <NavLink to="/accounting/assistant"><Bot size={20} aria-hidden />ИИ-ассистент</NavLink>}
          {recent.length > 0 && <span className="acc-side-label">Турниры</span>}
          {recent.map((t) => (
            <NavLink
              key={t.id}
              to={`/accounting/t/${t.id}`}
              className={({ isActive }) => clsx('acc-side-item', isActive && 'active')}
            >
              <b>{t.title}</b>
              <small className={clsx(statusNote(t) === 'не закрыт' && 'acc-warn')}>
                {day(t.date)}, {statusNote(t)}
              </small>
            </NavLink>
          ))}
        </nav>
        <div className="acc-user">
          <span>{me.name}</span>
          {!inTelegram && <Button variant="quiet" onClick={logout}><LogOut size={16} aria-hidden />Выйти</Button>}
        </div>
      </aside>

      <main className="acc-main">
        {!nested && (
          <div className="acc-mobile-top">
            {inTelegram && <Link to="/profile" aria-label="Назад в приложение"><ChevronLeft size={24} /></Link>}
            <b>Бухгалтерия</b>
            {!inTelegram && <Button variant="quiet" onClick={logout}>Выйти</Button>}
          </div>
        )}
        {!nested && (
          <nav className="acc-segment" aria-label="Разделы">
            <NavLink end to="/accounting">Обзор</NavLink>
            <NavLink to="/accounting/cash">Касса</NavLink>
            <NavLink to="/accounting/balances">Балансы</NavLink>
            <NavLink to="/accounting/stats">Статистика</NavLink>
            <NavLink to="/accounting/journal">Журнал</NavLink>
            {assistant.data && <NavLink to="/accounting/assistant">ИИ</NavLink>}
          </nav>
        )}
        <Routes>
          <Route path="/accounting" element={<OverviewPage today={me.today} />} />
          <Route path="/accounting/cash" element={<CashPage today={me.today} />} />
          <Route path="/accounting/balances" element={<BalancesPage />} />
          <Route path="/accounting/stats" element={<StatsPage today={me.today} />} />
          <Route path="/accounting/journal" element={<JournalPage />} />
          <Route path="/accounting/assistant" element={<AssistantPage />} />
          <Route path="/accounting/t/:id" element={<TournamentPage today={me.today} />} />
          <Route path="/accounting/t/:id/:tab" element={<TournamentPage today={me.today} />} />
          <Route path="*" element={<Navigate to="/accounting" replace />} />
        </Routes>
      </main>
    </div>
  )
}
