import { useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { leagueAuthApi } from '@/lib/api/leagueAuth'
import { leaguesApi } from '@/lib/api/leagues'
import { clearSession, hasSession } from '@/lib/leagueSession'

import { CheckIcon } from '@/league/icons'
import { plural } from '@/league/theme'
import { PLButton, PLScreen } from '@/league/ui'

/**
 * Placeholder landing after onboarding. The real league home (matchdays,
 * standings, divisions) lands here next — for now it confirms the session +
 * membership work end-to-end.
 */
export function LeagueHomePage() {
  const navigate = useNavigate()

  const { data: me, isLoading } = useQuery({
    queryKey: ['league', 'me'],
    queryFn: leagueAuthApi.me,
    enabled: hasSession(),
  })

  const { data: memberships } = useQuery({
    queryKey: ['league', 'my-memberships'],
    queryFn: leaguesApi.myMemberships,
    enabled: hasSession(),
  })

  const { data: leagues } = useQuery({
    queryKey: ['league', 'public-leagues'],
    queryFn: leaguesApi.listPublic,
    enabled: hasSession(),
  })

  useEffect(() => {
    if (!hasSession()) navigate('/league', { replace: true })
  }, [navigate])

  const leagueNames = useMemo(() => {
    if (!memberships || !leagues) return []
    const byId = new Map(leagues.map((l) => [l.id, l.name]))
    return memberships.map((m) => byId.get(m.league_id)).filter(Boolean) as string[]
  }, [memberships, leagues])

  const count = memberships?.length ?? 0

  const logout = () => {
    clearSession()
    navigate('/league', { replace: true })
  }

  return (
    <PLScreen>
      <div className="flex flex-1 flex-col items-center justify-center text-center pl-fade-up">
        <div
          className="pl-brand-gradient mb-6 flex h-[82px] w-[82px] items-center justify-center rounded-[26px] text-white"
          style={{ boxShadow: '0 16px 40px -8px var(--pl-brand)' }}
        >
          <CheckIcon size={40} strokeWidth={2.4} />
        </div>

        <h1 className="pl-display text-[28px] font-bold">Ты в игре!</h1>
        <p className="mt-2.5 max-w-[290px] text-[14px] leading-[1.5] text-pl-mut">
          {isLoading
            ? 'Загружаем профиль…'
            : me
              ? `${me.first_name}${me.city ? `, ${me.city}` : ''} · уровень ${me.level ?? 'C'}.`
              : 'Аккаунт готов.'}
          {count > 0 && (
            <>
              {' '}
              {leagueNames.length
                ? `Ты в ${leagueNames.join(', ')}.`
                : `Ты в ${count} ${plural(count, 'лиге', 'лигах', 'лигах')}.`}
            </>
          )}
        </p>

        <div className="mt-8 w-full">
          <PLButton variant="surface" onClick={logout}>
            Выйти
          </PLButton>
        </div>

        <p className="mt-4 text-[11px] text-pl-dim">Матчдэи, таблица и дивизионы — в разработке.</p>
      </div>
    </PLScreen>
  )
}
