import { Routes, Route, Navigate } from 'react-router-dom'
import { useEffect } from 'react'
import { Layout } from '@/components/layout/Layout'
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
import { CreateTournamentPage } from '@/pages/CreateTournamentPage'
import { TournamentDetailPage } from '@/pages/TournamentDetailPage'
import { SubmitScorePage } from '@/pages/SubmitScorePage'
import { initTelegram } from '@/lib/telegram'

export default function App() {
  useEffect(() => {
    initTelegram()
  }, [])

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
        {/* Tournaments */}
        <Route path="/tournaments" element={<TournamentsPage />} />
        <Route path="/tournaments/create" element={<CreateTournamentPage />} />
        <Route path="/tournaments/:id" element={<TournamentDetailPage />} />
        <Route path="/tournaments/:tournamentId/matches/:matchId/score" element={<SubmitScorePage />} />
      </Route>
    </Routes>
  )
}
