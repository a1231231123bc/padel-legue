import { useQuery } from '@tanstack/react-query'
import { paymentsApiClient } from '@/lib/api'
import type { FreeGames } from '@/lib/api'

export function useFreeGames(enabled = true) {
  return useQuery({
    queryKey: ['free-games'],
    queryFn: paymentsApiClient.freeGames,
    enabled,
    staleTime: 30_000,
  }).data
}

/** How many free games can be used for a game on this day ("2026-12-31"). */
export function freeGamesOn(data: FreeGames | undefined, day: string): number {
  return (data?.grants ?? [])
    .filter((g) => g.valid_until === null || day <= g.valid_until)
    .reduce((sum, g) => sum + g.left, 0)
}
