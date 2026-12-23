import { UserX } from 'lucide-react'
import { useState } from 'react'

import { BloomButton } from '@/components/bloom/BloomActionBar'
import { BloomSheet } from '@/components/bloom/BloomSheet'
import { tr } from '@/i18n'
import type { Tournament, TournamentMatch } from '@/lib/api'

function pair(a: TournamentMatch['team1_player1'], b: TournamentMatch['team1_player1']): string {
  return [a, b].map((u) => u?.first_name ?? '—').join(' + ')
}

/**
 * Bloom: one «Команда не пришла» button for the whole round instead of two in
 * every match card. The organizer picks the pair that did not show up.
 */
export function NoShow({
  tournament,
  onWalkover,
}: {
  tournament: Tournament
  onWalkover: (matchId: number, winnerTeam: 1 | 2) => void
}) {
  const [open, setOpen] = useState(false)
  const waiting = (tournament.matches ?? []).filter(
    (m) => m.status === 'scheduled'
      && (m.team1_player1 || m.team1_player2)
      && (m.team2_player1 || m.team2_player2),
  )
  if (waiting.length === 0) return null

  // Later rounds are hidden on Bloom, so only the round being played counts.
  const round = Math.min(...waiting.map((m) => m.round))
  const current = waiting.filter((m) => m.round === round).sort((a, b) => a.match_number - b.match_number)

  return (
    <>
      <BloomButton tone="secondary" size="md" className="mt-4" onClick={() => setOpen(true)}>
        <UserX className="h-4 w-4" strokeWidth={2} />
        {tr('Команда не пришла')}
      </BloomButton>
      {open && (
        <BloomSheet onClose={() => setOpen(false)}>
          <p className="text-tg-text text-base font-bold">{tr('Раунд {n}: кто не пришёл?', { n: round })}</p>
          <p className="text-tg-muted text-[13px] mt-1">{tr('Победа достанется соперникам, без счёта.')}</p>
          {current.map((m) => (
            <div key={m.id} className="mt-4">
              <p className="text-[12px] text-tg-muted mb-1.5">
                {tr('Корт')} {m.court_number ?? m.match_number}
              </p>
              <div className="flex flex-col gap-2">
                {([1, 2] as const).map((absent) => (
                  <button
                    key={absent}
                    type="button"
                    onClick={() => {
                      setOpen(false)
                      onWalkover(m.id, absent === 1 ? 2 : 1)
                    }}
                    className="w-full rounded-[14px] border border-tg-border px-3 py-3 text-left text-[14px] text-tg-text active:opacity-70"
                  >
                    {absent === 1 ? pair(m.team1_player1, m.team1_player2) : pair(m.team2_player1, m.team2_player2)}
                  </button>
                ))}
              </div>
            </div>
          ))}
          <BloomButton tone="secondary" size="md" className="mt-4" onClick={() => setOpen(false)}>
            {tr('Отмена')}
          </BloomButton>
        </BloomSheet>
      )}
    </>
  )
}
