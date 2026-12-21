import { Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { Layout } from '@/components/layout/Layout'
// Eager: hot path (home, bookings, tournaments list/detail, profile)
import { HomePage } from '@/pages/HomePage'
import { CourtsPage } from '@/pages/CourtsPage'
import { CourtDetailPage } from '@/pages/CourtDetailPage'
import { DateTimePage } from '@/pages/DateTimePage'
import { PlayersPage } from '@/pages/PlayersPage'
import { ConfirmPage } from '@/pages/ConfirmPage'
import { SuccessPage } from '@/pages/SuccessPage'
import { BookingsPage } from '@/pages/BookingsPage'
import { ProfilePage } from '@/pages/ProfilePage'
import { TournamentsPage } from '@/pages/TournamentsPage'
import { TournamentDetailPage } from '@/pages/TournamentDetailPage'
import { OnboardingPage } from '@/pages/OnboardingPage'
import { RatingPage } from '@/pages/RatingPage'

// Lazy: secondary flows. Each becomes its own bundle, fetched on demand.
const CreateTournamentPage = lazy(() => import('@/pages/CreateTournamentPage').then((m) => ({ default: m.CreateTournamentPage })))
const TournamentConfirmInvitePage = lazy(() => import('@/pages/TournamentConfirmInvitePage').then((m) => ({ default: m.TournamentConfirmInvitePage })))
const SubmitScorePage = lazy(() => import('@/pages/SubmitScorePage').then((m) => ({ default: m.SubmitScorePage })))
const NotificationsPage = lazy(() => import('@/pages/NotificationsPage').then((m) => ({ default: m.NotificationsPage })))
const AppInfoPage = lazy(() => import('@/pages/AppInfoPage').then((m) => ({ default: m.AppInfoPage })))

// Lazy: admin (rarely visited by regular users)
const AdminAccessPage = lazy(() => import('@/pages/AdminAccessPage').then((m) => ({ default: m.AdminAccessPage })))
const AdminCourtsPage = lazy(() => import('@/pages/AdminCourtsPage').then((m) => ({ default: m.AdminCourtsPage })))
const AdminLoginPage = lazy(() => import('@/pages/AdminLoginPage').then((m) => ({ default: m.AdminLoginPage })))
const AdminDashboardPage = lazy(() => import('@/pages/AdminDashboardPage').then((m) => ({ default: m.AdminDashboardPage })))
const AdminTournamentDashboardPage = lazy(() => import('@/pages/AdminTournamentDashboardPage').then((m) => ({ default: m.AdminTournamentDashboardPage })))
const AdminUserDashboardPage = lazy(() => import('@/pages/AdminUserDashboardPage').then((m) => ({ default: m.AdminUserDashboardPage })))
const AdminPaymentsPage = lazy(() => import('@/pages/AdminPaymentsPage').then((m) => ({ default: m.AdminPaymentsPage })))

// Lazy: Padel League (phone/OAuth onboarding — separate design system, own chrome)
const LeagueWelcomePage = lazy(() => import('@/pages/league/LeagueWelcomePage').then((m) => ({ default: m.LeagueWelcomePage })))
const LeaguePhonePage = lazy(() => import('@/pages/league/LeaguePhonePage').then((m) => ({ default: m.LeaguePhonePage })))
const LeagueOtpPage = lazy(() => import('@/pages/league/LeagueOtpPage').then((m) => ({ default: m.LeagueOtpPage })))
const LeagueProfilePage = lazy(() => import('@/pages/league/LeagueProfilePage').then((m) => ({ default: m.LeagueProfilePage })))
const LeagueRolePage = lazy(() => import('@/pages/league/LeagueRolePage').then((m) => ({ default: m.LeagueRolePage })))
const LeagueLevelPage = lazy(() => import('@/pages/league/LeagueLevelPage').then((m) => ({ default: m.LeagueLevelPage })))
const LeagueJoinPage = lazy(() => import('@/pages/league/LeagueJoinPage').then((m) => ({ default: m.LeagueJoinPage })))
const LeagueDonePage = lazy(() => import('@/pages/league/LeagueDonePage').then((m) => ({ default: m.LeagueDonePage })))
const LeagueSoonPage = lazy(() => import('@/pages/league/LeagueSoonPage').then((m) => ({ default: m.LeagueSoonPage })))
const LeagueHomePage = lazy(() => import('@/pages/league/LeagueHomePage').then((m) => ({ default: m.LeagueHomePage })))

// Lazy: payment result pages (only seen at the end of a payment flow)
const PaymentSuccessPage = lazy(() => import('@/pages/PaymentSuccessPage').then((m) => ({ default: m.PaymentSuccessPage })))
const PaymentCancelPage = lazy(() => import('@/pages/PaymentCancelPage').then((m) => ({ default: m.PaymentCancelPage })))
const PaymentFailurePage = lazy(() => import('@/pages/PaymentFailurePage').then((m) => ({ default: m.PaymentFailurePage })))
const PaymentZiinaRedirectPage = lazy(() => import('@/pages/PaymentZiinaRedirectPage').then((m) => ({ default: m.PaymentZiinaRedirectPage })))
import { getTgStartParam, initTelegram } from '@/lib/telegram'
import { tournamentsApi, usersApi } from '@/lib/api'

const ONBOARDED_KEY = 'padelbook_onboarded'

export default function App() {
  const navigate = useNavigate()
  const location = useLocation()
  const deepLinkHandledRef = useRef(false)
  const [isBootstrapping, setIsBootstrapping] = useState(true)
  const [showOnboarding, setShowOnboarding] = useState(false)

  // Padel League has its own auth/design system — skip the Telegram bootstrap,
  // `me` query and onboarding gate entirely for these routes.
  const isLeagueRoute = location.pathname === '/league' || location.pathname.startsWith('/league/')

  const { data: me } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
    enabled: !isBootstrapping && !isLeagueRoute,
  })

  useEffect(() => {
    initTelegram()
  }, [])

  useEffect(() => {
    if (deepLinkHandledRef.current) return

    const startedAt = Date.now()
    const finishBoot = () => {
      const elapsed = Date.now() - startedAt
      const remaining = Math.max(0, 450 - elapsed)
      window.setTimeout(() => setIsBootstrapping(false), remaining)
    }

    const queryStartParam = new URLSearchParams(window.location.search).get('startapp')
    const startParam = getTgStartParam() ?? queryStartParam
    if (!startParam?.startsWith('tournament_')) {
      deepLinkHandledRef.current = true
      finishBoot()
      return
    }

    const isConfirmInvite = startParam.startsWith('tournament_confirminvite_')
    const isPay = startParam.startsWith('tournament_pay_')
    const entryCode = (
      isConfirmInvite
        ? startParam.replace('tournament_confirminvite_', '').trim().toUpperCase()
        : isPay
          ? startParam.replace('tournament_pay_', '').trim().toUpperCase()
          : startParam.replace('tournament_', '').trim().toUpperCase()
    )
    if (!entryCode) {
      deepLinkHandledRef.current = true
      finishBoot()
      return
    }

    deepLinkHandledRef.current = true
    void tournamentsApi.byCode(entryCode)
      .then((tournament) => {
        const targetPath = isConfirmInvite
          ? `/tournaments/${tournament.id}/confirm-invite`
          : `/tournaments/${tournament.id}`
        const state = isPay ? { openPayment: true } as const : undefined
        navigate(targetPath, { replace: true, state })
      })
      .catch(() => {
        // keep current route if code is invalid or tournament is missing
      })
      .finally(() => {
        finishBoot()
      })
  }, [location.pathname, navigate])

  useEffect(() => {
    if (!isLeagueRoute && !isBootstrapping && me && !localStorage.getItem(ONBOARDED_KEY) && me.games_count === 0) {
      setShowOnboarding(true)
    }
  }, [isBootstrapping, me, isLeagueRoute])

  // Padel League routes render immediately with their own shell.
  if (isLeagueRoute) {
    return (
      <ErrorBoundary>
        <Suspense fallback={<RouteSpinner />}>
          <LeagueRoutes />
        </Suspense>
      </ErrorBoundary>
    )
  }

  if (isBootstrapping) {
    return (
      <div className="min-h-screen bg-tg-bg max-w-md mx-auto flex items-center justify-center px-6">
        <div className="flex flex-col items-center gap-4">
          <div className="relative w-14 h-14">
            <div className="absolute inset-0 rounded-full border-4 border-tg-accent/20 border-t-tg-accent animate-spin" />
            <div className="absolute inset-2 rounded-full bg-gradient-to-br from-tg-accent2 to-tg-accent" />
          </div>
          <p className="text-tg-muted text-sm font-semibold">Загружаем PadelBook...</p>
        </div>
      </div>
    )
  }

  if (showOnboarding) {
    return (
      <OnboardingPage
        onComplete={() => {
          localStorage.setItem(ONBOARDED_KEY, '1')
          setShowOnboarding(false)
        }}
      />
    )
  }

  return (
    <ErrorBoundary>
      <Suspense fallback={<RouteSpinner />}>
        <AppRoutes />
      </Suspense>
    </ErrorBoundary>
  )
}

function RouteSpinner() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-tg-accent/20 border-t-tg-accent" />
    </div>
  )
}

function LeagueRoutes() {
  return (
    <Routes>
      <Route path="/league" element={<LeagueWelcomePage />} />
      <Route path="/league/phone" element={<LeaguePhonePage />} />
      <Route path="/league/otp" element={<LeagueOtpPage />} />
      <Route path="/league/profile" element={<LeagueProfilePage />} />
      <Route path="/league/role" element={<LeagueRolePage />} />
      <Route path="/league/level" element={<LeagueLevelPage />} />
      <Route path="/league/join" element={<LeagueJoinPage />} />
      <Route path="/league/done" element={<LeagueDonePage />} />
      <Route path="/league/soon" element={<LeagueSoonPage />} />
      <Route path="/league/home" element={<LeagueHomePage />} />
      <Route path="*" element={<Navigate to="/league" replace />} />
    </Routes>
  )
}

function AppRoutes() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/home" replace />} />
        <Route path="/home" element={<HomePage />} />
        <Route path="/courts" element={<CourtsPage />} />
        <Route path="/courts/:id" element={<CourtDetailPage />} />
        <Route path="/booking/datetime" element={<DateTimePage />} />
        <Route path="/booking/players" element={<PlayersPage />} />
        <Route path="/booking/confirm" element={<ConfirmPage />} />
        <Route path="/booking/success" element={<SuccessPage />} />
        <Route path="/bookings" element={<BookingsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/rating" element={<RatingPage />} />
        <Route path="/about" element={<AppInfoPage />} />
        <Route path="/admin/access" element={<AdminAccessPage />} />
        <Route path="/admin" element={<AdminLoginPage />} />
        <Route
          path="/admin/courts"
          element={<ProtectedRoute><AdminCourtsPage /></ProtectedRoute>}
        />
        <Route
          path="/admin/dashboard"
          element={<ProtectedRoute><AdminDashboardPage /></ProtectedRoute>}
        />
        <Route
          path="/admin/tournaments/:id"
          element={<ProtectedRoute><AdminTournamentDashboardPage /></ProtectedRoute>}
        />
        <Route
          path="/admin/users/:id"
          element={<ProtectedRoute><AdminUserDashboardPage /></ProtectedRoute>}
        />
        <Route
          path="/admin/payments"
          element={<ProtectedRoute><AdminPaymentsPage /></ProtectedRoute>}
        />
        <Route path="/notifications" element={<NotificationsPage />} />
        {/* Payments */}
        <Route path="/payments/ziina-redirect" element={<PaymentZiinaRedirectPage />} />
        <Route path="/payments/:id/success" element={<PaymentSuccessPage />} />
        <Route path="/payments/:id/cancel" element={<PaymentCancelPage />} />
        <Route path="/payments/:id/failure" element={<PaymentFailurePage />} />
        <Route path="/payments/test/success" element={<PaymentSuccessPage />} />
        <Route path="/payments/test/cancel" element={<PaymentCancelPage />} />
        <Route path="/payments/test/failure" element={<PaymentFailurePage />} />
        {/* Tournaments */}
        <Route path="/tournaments" element={<TournamentsPage />} />
        <Route path="/tournaments/create" element={<CreateTournamentPage />} />
        <Route path="/tournaments/:id/edit" element={<CreateTournamentPage />} />
        <Route path="/tournaments/:id/confirm-invite" element={<TournamentConfirmInvitePage />} />
        <Route path="/tournaments/:id" element={<TournamentDetailPage />} />
        <Route path="/tournaments/:tournamentId/matches/:matchId/score" element={<SubmitScorePage />} />
      </Route>
    </Routes>
  )
}
