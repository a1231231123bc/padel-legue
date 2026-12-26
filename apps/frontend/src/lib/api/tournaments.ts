import { api } from '@/lib/apiClient'

export type TournamentFormat =
  | 'round_robin'
  | 'single_elimination'
  | 'americano'
  | 'mexicano'
  | 'king_of_court'
  | 'doubles_matches'
  | 'social_games'
  | 'escalera'

export type TournamentStatus = 'draft' | 'registration' | 'active' | 'completed' | 'cancelled'
export type MatchStatus = 'scheduled' | 'pending_confirmation' | 'completed'
export type Level = 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'

export interface UserSnippet {
  id: number
  first_name: string
  last_name: string | null
  username: string | null
  photo_url: string | null
  level: Level
  rating: number
  gender?: 'female' | 'male' | null
  /** Labelled as an organizer in every game: runs the club together with others. */
  club_organizer?: boolean
}

export interface TournamentParticipant {
  id: number
  user: UserSnippet
  partner: UserSnippet | null
  seed: number | null
  /** Level group; null when the tournament is not split. */
  group_no?: number | null
  status: 'confirmed' | 'waitlisted' | 'invited'
  paid?: boolean // true/false when tournament has price; undefined when free
  /** Paid by the link, an admin has yet to confirm. */
  payment_review?: boolean
  /** Chose cash on site in a game with a payment link. */
  pays_cash?: boolean
}

export interface LevelGroup {
  no: number
  name: string
  format: TournamentFormat
  court_numbers: number[]
  /** null = the format's default */
  rounds: number | null
}

/** Start screen setup; every save replaces the previous one. */
export interface TournamentSetup {
  /** Empty = everybody plays together. */
  groups: Array<Omit<LevelGroup, 'no'> & { user_ids: number[] }>
  pairs: Array<[number, number]>
}

export interface TournamentMatch {
  id: number
  group_no?: number | null
  round: number
  match_number: number
  court_number: number | null
  scheduled_time: string | null
  court_id: number | null
  team1_player1: UserSnippet | null
  team1_player2: UserSnippet | null
  team2_player1: UserSnippet | null
  team2_player2: UserSnippet | null
  status: MatchStatus
  score_team1: string | null
  score_team2: string | null
  winner_team: number | null
  is_walkover?: boolean
}

export interface LeaderboardEntry {
  rank: number
  group_no?: number | null
  user: UserSnippet
  partner: UserSnippet | null
  wins: number
  losses: number
  points: number
  sets_won: number
  sets_lost: number
  set_diff: number
}

export interface Tournament {
  id: number
  title: string
  description: string | null
  format: TournamentFormat
  status: TournamentStatus
  date: string
  start_time: string
  venue_name: string
  courts_count: number
  court_numbers?: number[] | null
  min_level: Level
  max_level: Level
  format_settings: Record<string, number | string | boolean>
  /** Pay by this link and send the bot a receipt. null: in the app or in cash. */
  payment_link?: string | null
  /** What the viewer pays: less than the game's price with a discount. Only in the details of one game. */
  my_price_aed?: number | null
  refund_deadline_hours: number
  refund_until: string | null
  level_groups?: LevelGroup[]
  max_participants: number
  entry_code: string
  /** The game has a post in the community chat. */
  announced: boolean
  organizer: UserSnippet
  participant_count: number
  waitlist_count: number
  created_at: string
  completed_at?: string | null
  champion_user_ids?: number[] | null
  participants?: TournamentParticipant[]
  matches?: TournamentMatch[]
  leaderboard?: LeaderboardEntry[]
}

export interface ChampionEntry {
  tournament_id: number
  title: string
  format: TournamentFormat
  date: string
  completed_at: string | null
  entry_code: string
  champions: Array<{
    id: number
    first_name: string
    last_name: string | null
    username: string | null
    photo_url: string | null
    level: Level
  }>
}

export interface HeadToHead {
  me: number
  other: number
  wins: number
  losses: number
  total: number
}

export interface TournamentCreate {
  title: string
  description?: string
  format: TournamentFormat
  date: string
  start_time: string
  venue_name: string
  courts_count: number
  min_level: Level
  max_level: Level
  format_settings?: Record<string, number | string | boolean>
}

export interface ReplaceParticipantPayload {
  new_user_id?: number
  new_username?: string
}

export interface AddManualParticipantPayload {
  username?: string
  name?: string
  level?: Level
}

export const tournamentsApi = {
  list: (all = false) =>
    api.get<Tournament[]>('/tournaments/', { params: all ? { all: true } : {} }).then((r) => r.data),
  get: (id: number) =>
    api.get<Tournament>(`/tournaments/${id}`).then((r) => r.data),
  byCode: (entryCode: string) =>
    api.get<Tournament>(`/tournaments/by-code/${entryCode}`).then((r) => r.data),
  create: (data: TournamentCreate) =>
    api.post<Tournament>('/tournaments/', data).then((r) => r.data),
  update: (id: number, data: TournamentCreate) =>
    api.patch<Tournament>(`/tournaments/${id}`, data).then((r) => r.data),
  /** Standard group announcement for these settings, as editable plain text. */
  announcementText: (data: TournamentCreate) =>
    api.post<{ text: string }>('/tournaments/announcement-text', data).then((r) => r.data.text),
  setScoreEntry: (id: number, scoreEntry: 'participants' | 'organizer') =>
    api.put<Tournament>(`/tournaments/${id}/score-entry`, { score_entry: scoreEntry }).then((r) => r.data),
  uploadAnnouncementImage: (jpeg: Blob) =>
    api
      .post<{ token: string }>('/announcement-images/', jpeg, { headers: { 'Content-Type': 'image/jpeg' } })
      .then((r) => r.data.token),
  open: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/open`).then((r) => r.data),
  /** Post an open game to the group; replaces the previous post. */
  announce: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/announce`).then((r) => r.data),
  join: (entryCode: string) =>
    api.post<Tournament>(`/tournaments/join/${entryCode}`).then((r) => r.data),
  leave: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/leave`).then((r) => r.data),
  setup: (id: number, setup: TournamentSetup) =>
    api.put<Tournament>(`/tournaments/${id}/setup`, setup).then((r) => r.data),
  start: (id: number, payload?: { court_numbers?: number[] }) =>
    api.post<Tournament>(`/tournaments/${id}/start`, payload ?? {}).then((r) => r.data),
  cancel: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/cancel`).then((r) => r.data),
  delete: (id: number) =>
    api.delete(`/tournaments/${id}`).then(() => undefined),
  kickParticipant: (tournamentId: number, userId: number) =>
    api.post<Tournament>(`/tournaments/${tournamentId}/participants/${userId}/kick`).then((r) => r.data),
  replaceParticipant: (
    tournamentId: number,
    userId: number,
    payload: ReplaceParticipantPayload,
  ) =>
    api.post<Tournament>(`/tournaments/${tournamentId}/participants/${userId}/replace`, payload).then((r) => r.data),
  addManualParticipant: (tournamentId: number, payload: AddManualParticipantPayload) =>
    api.post<Tournament>(`/tournaments/${tournamentId}/participants/manual`, payload).then((r) => r.data),
  complete: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/complete`).then((r) => r.data),
  finishAfterRound: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/finish-after-round`).then((r) => r.data),
  finishNow: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/finish-now`).then((r) => r.data),
  /** `total`: how many rounds there will be with the new one. */
  addRound: (id: number, payload: { total: number; group_no?: number }) =>
    api.post<Tournament>(`/tournaments/${id}/add-round`, payload).then((r) => r.data),
  repeatRound: (id: number, payload: { round: number; last_round: number; group_no?: number }) =>
    api.post<Tournament>(`/tournaments/${id}/repeat-round`, payload).then((r) => r.data),
  setLineup: (
    id: number,
    round: number,
    payload: {
      group_no?: number
      matches: { id: number; court_number: number | null; team1: [number, number]; team2: [number, number] }[]
      drop_score_ids: number[]
    },
  ) =>
    api.put<Tournament>(`/tournaments/${id}/rounds/${round}/lineup`, payload).then((r) => r.data),
  closeRegistration: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/close-registration`).then((r) => r.data),
  confirmWaitlist: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/waitlist/confirm`).then((r) => r.data),
  declineWaitlist: (id: number) =>
    api.post<Tournament>(`/tournaments/${id}/waitlist/decline`).then((r) => r.data),
  submitScore: (
    tournamentId: number,
    matchId: number,
    data: { score_team1: string; score_team2: string; winner_team: number | null; redraw_next?: boolean },
  ) =>
    api.post<TournamentMatch>(`/tournaments/${tournamentId}/matches/${matchId}/score`, data).then((r) => r.data),
  walkover: (tournamentId: number, matchId: number, winnerTeam: 1 | 2) =>
    api
      .post<TournamentMatch>(
        `/tournaments/${tournamentId}/matches/${matchId}/walkover`,
        { winner_team: winnerTeam },
      )
      .then((r) => r.data),
  champions: (limit = 20) =>
    api.get<ChampionEntry[]>('/tournaments/champions', { params: { limit } }).then((r) => r.data),
  h2h: (otherUserId: number) =>
    api.get<HeadToHead>(`/tournaments/h2h/${otherUserId}`).then((r) => r.data),
}
