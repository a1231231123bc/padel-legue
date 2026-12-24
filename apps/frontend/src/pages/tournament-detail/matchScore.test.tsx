import { expect, it, vi } from 'vitest'

vi.mock('@/lib/theme', () => ({ isBloom: true }))

const { matchScore } = await import('./utils')

it.each([
  ['21-3', '3-21', '21 : 3'],
  ['4-20', '20-4', '4 : 20'],
  ['6-4, 7-5', '4-6, 5-7', '6:4, 7:5'],
  ['6', '4', '6 : 4'], // stored before scores were normalized
  [null, null, '? : ?'],
])('%s and %s are shown once', (score_team1, score_team2, shown) => {
  expect(matchScore({ score_team1, score_team2 })).toBe(shown)
})
