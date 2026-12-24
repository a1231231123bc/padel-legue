/**
 * Level groups: one tournament split before the start into groups that never
 * meet, each with its own courts, format and table. Fixed pairs picked by hand
 * are saved together with the groups.
 */
import type {
  LeaderboardEntry,
  LevelGroup,
  Tournament,
  TournamentFormat,
  TournamentMatch,
  TournamentParticipant,
  TournamentSetup,
} from '@/lib/api'
import { LEVEL_RANK } from '@/lib/utils'
import { tr } from '@/i18n'

export type GroupDraft = TournamentSetup['groups'][number]

/** «Rounds» per format; for fixed pairs it is how many times all pairs meet. */
const ROUNDS: Partial<Record<TournamentFormat, { min: number; max: number; def: number }>> = {
  americano: { min: 1, max: 20, def: 6 },
  mexicano: { min: 2, max: 30, def: 6 },
  king_of_court: { min: 3, max: 40, def: 8 },
  round_robin: { min: 1, max: 10, def: 1 },
}

export function groupRounds(group: GroupDraft, players: number) {
  const limits = ROUNDS[group.format] ?? { min: 1, max: 20, def: 6 }
  // Two pairs would otherwise play a single match (same rule on the server).
  const def = group.format === 'round_robin' && players === 4 ? 3 : limits.def
  return { ...limits, value: group.rounds ?? def }
}

/** How many rounds a started game (or one of its groups) is set to have. */
export function plannedRounds(t: Tournament, groupNo?: number): number {
  const group = (t.level_groups ?? []).find((g) => g.no === groupNo)
  const set = Number(group ? group.rounds : t.format_settings?.rounds)
  return set || (ROUNDS[t.format]?.def ?? 4)
}

/** Players who hold a place (confirmed or invited), strongest first. */
export function placedPlayers(t: Tournament): TournamentParticipant[] {
  return (t.participants ?? [])
    .filter((p) => p.status !== 'waitlisted')
    .sort((a, b) => (LEVEL_RANK[b.user.level] ?? 0) - (LEVEL_RANK[a.user.level] ?? 0) || b.user.rating - a.user.rating)
}

const isC = (p: TournamentParticipant) => p.user.level.startsWith('C')

/** Pairs where both players point at each other. */
function savedPairs(players: TournamentParticipant[]): Array<[number, number]> {
  const partnerOf = new Map(players.map((p) => [p.user.id, p.partner?.id]))
  return players
    .filter((p) => p.partner && p.user.id < p.partner.id && partnerOf.get(p.partner.id) === p.user.id)
    .map((p) => [p.user.id, p.partner!.id])
}

/** Current setup; players who signed up after the split go to a group by level. */
export function setupOf(t: Tournament): TournamentSetup {
  const players = placedPlayers(t)
  const groups = t.level_groups ?? []
  const known = new Set(groups.map((g) => g.no))
  const groupNo = (p: TournamentParticipant) =>
    p.group_no != null && known.has(p.group_no) ? p.group_no : isC(p) ? 2 : 1
  return {
    groups: groups.map((g) => ({
      name: g.name,
      format: g.format,
      court_numbers: g.court_numbers,
      rounds: g.rounds,
      user_ids: players.filter((p) => groupNo(p) === g.no).map((p) => p.user.id),
    })),
    pairs: savedPairs(players),
  }
}

export function hasUnplaced(t: Tournament): boolean {
  return (t.level_groups ?? []).length > 0 && placedPlayers(t).some((p) => p.group_no == null)
}

/** First split: D levels in one group, C levels in the other, courts by head count. */
export function splitByLevel(t: Tournament): TournamentSetup {
  const players = placedPlayers(t)
  const d = players.filter((p) => !isC(p)).map((p) => p.user.id)
  const c = players.filter(isC).map((p) => p.user.id)
  const courts = Array.from({ length: t.courts_count }, (_, i) => i + 1)
  const share = players.length ? Math.round((courts.length * d.length) / players.length) : 1
  const dCourts = Math.min(courts.length - 1, Math.max(1, share))
  const make = (no: number, user_ids: number[], court_numbers: number[]): GroupDraft => ({
    name: `${tr('Группа')} ${no}`,
    format: ROUNDS[t.format] ? t.format : 'americano',
    rounds: null,
    court_numbers,
    user_ids,
  })
  const pairs = savedPairs(players).filter(([a, b]) => d.includes(a) === d.includes(b))
  return { groups: [make(1, d, courts.slice(0, dCourts)), make(2, c, courts.slice(dCourts))], pairs }
}

/** Why this group can't start; null when it can. */
export function groupProblem(format: TournamentFormat, courts: number, players: number): string | null {
  if (players < 4) return tr('Нужно минимум 4 игрока, сейчас {n}', { n: players })
  if (format === 'round_robin' && players % 2) return tr('Для фикс-пар нужно чётное число игроков, сейчас {n}', { n: players })
  // A spare court is fine, it just stays empty.
  if (format === 'king_of_court' && (players % 4 || players > courts * 4)) {
    return tr('Для «Короля корта» нужно ровно 4 игрока на корт: мест {places}, сейчас {n}', { places: courts * 4, n: players })
  }
  return null
}

/** Players without a court in each round. */
export function restingPlayers(format: TournamentFormat, courts: number, players: number): number {
  const onCourt = Math.min(courts, Math.floor(players / 4)) * 4
  return format === 'king_of_court' ? 0 : players - onCourt
}

/** What the matches and table views need to show one group as a tournament. */
export function groupTournament(t: Tournament, group: LevelGroup): Tournament {
  const mine = (x: TournamentMatch | LeaderboardEntry) => x.group_no === group.no
  return {
    ...t,
    format: group.format,
    courts_count: group.court_numbers.length,
    court_numbers: group.court_numbers,
    matches: (t.matches ?? []).filter(mine),
    leaderboard: (t.leaderboard ?? []).filter(mine),
  }
}
