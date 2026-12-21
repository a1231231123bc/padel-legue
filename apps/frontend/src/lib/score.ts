/**
 * Match scores are stored per team as "won-lost" pairs, one per set:
 * team 1 "6-4, 7-5", team 2 "4-6, 5-7" (point formats: "21-15" / "15-21").
 * These helpers turn that into what a person expects to read.
 */

/** What one side scored, set by set: "6-4, 7-5" → "6 7", "21-15" → "21". */
export function sideScore(score: string | null | undefined): string {
  if (!score) return ''
  if (!score.includes('-')) return score
  return score
    .split(',')
    .map((part) => part.trim().split('-')[0])
    .join(' ')
}

/** The whole result on one line: "6:4, 7:5" or "21:15". */
export function matchScore(
  scoreTeam1: string | null | undefined,
  scoreTeam2: string | null | undefined,
): string {
  if (!scoreTeam1) return ''
  // Results saved before scores were normalised can be free text.
  if (!scoreTeam1.includes('-')) return `${scoreTeam1} : ${scoreTeam2 ?? ''}`
  return scoreTeam1
    .split(',')
    .map((part) => part.trim().replace('-', ':'))
    .join(', ')
}

/** "6-4, 7-5" → [[6, 4], [7, 5]]; [] when it is not in that form. */
export function parseSets(score: string | null | undefined): [number, number][] {
  if (!score) return []
  const sets: [number, number][] = []
  for (const part of score.split(',')) {
    const m = part.trim().match(/^(\d{1,3})\s*[-:]\s*(\d{1,3})$/)
    if (!m) return []
    sets.push([Number(m[1]), Number(m[2])])
  }
  return sets
}

/** Formats where a match is one game to N points, not sets. */
export const POINT_FORMATS = new Set(['americano', 'mexicano', 'king_of_court'])
