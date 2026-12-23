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
import { RulesPage } from '@/pages/RulesPage'
import { TournamentsPage } from '@/pages/TournamentsPage'
import { TournamentDetailPage } from '@/pages/TournamentDetailPage'
import { OnboardingPage } from '@/pages/OnboardingPage'
import { RatingPage } from '@/pages/RatingPage'

// Lazy: secondary flows. Each becomes its own bundle, fetched on demand.
const CreateTournamentPage = lazy(() => import('@/pages/CreateTournamentPage').then((m) => ({ default: m.CreateTournamentPage })))
const TournamentStartPage = lazy(() => import('@/pages/TournamentStartPage').then((m) => ({ default: m.TournamentStartPage })))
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

// Lazy: payment result pages (only seen at the end of a payment flow)
const PaymentSuccessPage = lazy(() => import('@/pages/PaymentSuccessPage').then((m) => ({ default: m.PaymentSuccessPage })))
const PaymentCancelPage = lazy(() => import('@/pages/PaymentCancelPage').then((m) => ({ default: m.PaymentCancelPage })))
const PaymentFailurePage = lazy(() => import('@/pages/PaymentFailurePage').then((m) => ({ default: m.PaymentFailurePage })))
const PaymentZiinaRedirectPage = lazy(() => import('@/pages/PaymentZiinaRedirectPage').then((m) => ({ default: m.PaymentZiinaRedirectPage })))
import { cloudGet, cloudSet, getTgStartParam, initTelegram } from '@/lib/telegram'
import { tournamentsApi, usersApi } from '@/lib/api'
import { useAppSkin } from '@/lib/skin'
import { BRAND_NAME, isBloom } from '@/lib/theme'
import { tr, useLang } from '@/i18n'

const ONBOARDED_KEY = 'padelbook_onboarded'

// App is mounted again after a visit to /accounting; the link the Mini App was
// opened with must not be followed a second time.
let startParamHandled = false

export default function App() {
  const navigate = useNavigate()
  const location = useLocation()
  const lang = useLang((s) => s.lang)
  const setLang = useLang((s) => s.setLang)
  const deepLinkHandledRef = useRef(false)
  const [isBootstrapping, setIsBootstrapping] = useState(true)
  const [showOnboarding, setShowOnboarding] = useState(false)
  // Bloom: 'gender' = level already chosen earlier, only ask for gender.
  const [onboardingMode, setOnboardingMode] = useState<'full' | 'gender'>('full')
  const onboardingCheckedRef = useRef(false)
  // Bloom: keep the loading screen until we know whether to show onboarding,
  // so the home screen doesn't flash and jump before the survey.
  const [onboardingResolved, setOnboardingResolved] = useState(!isBloom)

  const { data: me, isError: meFailed } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 5 * 60_000,
    enabled: !isBootstrapping,
  })
  useAppSkin(me)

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
    const startParam = startParamHandled ? null : getTgStartParam() ?? queryStartParam
    startParamHandled = true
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
    if (isBloom) return
    if (!isBootstrapping && me && !localStorage.getItem(ONBOARDED_KEY) && me.games_count === 0) {
      setShowOnboarding(true)
    }
  }, [isBootstrapping, me])

  // Bloom: the "level chosen" flag also lives in Telegram CloudStorage, so a new
  // device or a cleared WebView doesn't ask for the level again. Gender comes
  // from the server: players without it get a gender-only step.
  useEffect(() => {
    if (!isBloom || isBootstrapping || !me || onboardingCheckedRef.current) return
    onboardingCheckedRef.current = true
    void (async () => {
      let levelDone = Boolean(localStorage.getItem(ONBOARDED_KEY)) || me.games_count > 0
      if (!levelDone) levelDone = (await cloudGet(ONBOARDED_KEY)) === '1'
      if (levelDone) {
        localStorage.setItem(ONBOARDED_KEY, '1')
        cloudSet(ONBOARDED_KEY, '1')
      }
      if (!levelDone || !me.gender) {
        setOnboardingMode(levelDone ? 'gender' : 'full')
        setShowOnboarding(true)
      }
      setOnboardingResolved(true)
    })()
  }, [isBootstrapping, me])

  useEffect(() => {
    if (meFailed) setOnboardingResolved(true)
  }, [meFailed])

  // One language for the app, the bot and notifications, saved on the server.
  // On start the saved one wins (the player may have picked it in the bot);
  // the switch in the app saves a new choice itself (LanguageSwitcher).
  const langSynced = useRef(false)
  useEffect(() => {
    if (!me || langSynced.current) return
    langSynced.current = true
    if (me.language === 'ru' || me.language === 'en') {
      if (me.language !== lang) setLang(me.language)
    } else {
      void usersApi.updateMe({ language: lang }).catch(() => {})
    }
  }, [me, lang, setLang])

  if (isBootstrapping || !onboardingResolved) {
    return (
      <div className="min-h-screen bg-tg-bg max-w-md mx-auto flex items-center justify-center px-6">
        <div className="flex flex-col items-center gap-4">
          <div className="relative w-14 h-14">
            <div className="absolute inset-0 rounded-full border-4 border-tg-accent/20 border-t-tg-accent animate-spin" />
            <div className="absolute inset-2 rounded-full bg-gradient-to-br from-tg-accent2 to-tg-accent" />
          </div>
          <p className="text-tg-muted text-sm font-semibold">{tr('Загружаем {brand}...', { brand: BRAND_NAME })}</p>
        </div>
      </div>
    )
  }

  if (showOnboarding) {
    return (
      <OnboardingPage
        key={lang}
        mode={onboardingMode}
        askGender={isBloom && !me?.gender}
        onLevelSaved={() => {
          localStorage.setItem(ONBOARDED_KEY, '1')
          if (isBloom) cloudSet(ONBOARDED_KEY, '1')
        }}
        onComplete={() => {
          localStorage.setItem(ONBOARDED_KEY, '1')
          if (isBloom) cloudSet(ONBOARDED_KEY, '1')
          setShowOnboarding(false)
        }}
      />
    )
  }

  return (
    <ErrorBoundary>
      <Suspense fallback={<RouteSpinner />}>
        <AppRoutes key={lang} />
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
        {!isBloom && <Route path="/about" element={<AppInfoPage />} />}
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
        {isBloom && <Route path="/rules" element={<RulesPage />} />}
        {isBloom && <Route path="/tournaments/:id/start" element={<TournamentStartPage />} />}
        <Route path="/tournaments/:id" element={<TournamentDetailPage />} />
        <Route path="/tournaments/:tournamentId/matches/:matchId/score" element={<SubmitScorePage />} />
      </Route>
    </Routes>
  )
}
