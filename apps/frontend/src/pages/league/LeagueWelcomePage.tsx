import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'

import { leagueAuthApi } from '@/lib/api/leagueAuth'

import { AppleIcon, GoogleGlyph, PhoneIcon } from '@/league/icons'
import { PLButton, PLScreen } from '@/league/ui'

export function LeagueWelcomePage() {
  const navigate = useNavigate()
  const [notice, setNotice] = useState('')

  const { data: providers } = useQuery({
    queryKey: ['league', 'providers'],
    queryFn: leagueAuthApi.providers,
    staleTime: 10 * 60_000,
    retry: false,
  })

  // When an OAuth provider is wired server-side its verify() flow goes here;
  // until then the button explains it's coming and nudges to phone login.
  const oauth = (key: 'apple' | 'google', label: string) => {
    if (providers?.[key]) {
      setNotice(`${label}: вход появится в следующем обновлении.`)
      return
    }
    setNotice(`${label} скоро — пока войди по телефону.`)
  }

  return (
    <PLScreen glow>
      <div className="flex flex-1 flex-col items-center justify-center text-center pl-fade-up">
        {/* Logo mark */}
        <div
          className="pl-brand-gradient mb-[22px] flex h-[66px] w-[66px] items-center justify-center rounded-[20px]"
          style={{ boxShadow: '0 16px 40px -8px var(--pl-brand)' }}
        >
          <div className="h-7 w-7 rounded-full border-[3px] border-white" />
        </div>

        <h1 className="pl-display text-[27px] font-bold leading-none">Padel League</h1>
        <p className="mt-2 mb-[34px] text-[13.5px] leading-[1.5] text-pl-mut">
          Лиги, сезоны, рейтинги.
          <br />
          Играй и поднимайся по дивизионам.
        </p>

        <div className="flex w-full flex-col gap-2.5">
          <PLButton variant="light" onClick={() => oauth('apple', 'Apple')}>
            <AppleIcon size={16} /> Продолжить с Apple
          </PLButton>
          <PLButton variant="surface" onClick={() => oauth('google', 'Google')}>
            <GoogleGlyph size={17} /> Продолжить с Google
          </PLButton>
        </div>

        <div className="my-[18px] flex w-full items-center gap-3">
          <div className="h-px flex-1 bg-pl-line" />
          <span className="text-[11px] text-pl-dim">или по номеру</span>
          <div className="h-px flex-1 bg-pl-line" />
        </div>

        <button
          onClick={() => navigate('/league/phone')}
          className="flex w-full items-center justify-center gap-2.5 rounded-pl border border-pl-brand px-4 py-[14px] text-[14px] font-bold text-pl-tx transition active:scale-[.985]"
          style={{ background: 'rgba(229,72,77,0.1)' }}
        >
          <PhoneIcon size={17} /> Войти по телефону
        </button>

        {notice && (
          <p className="mt-4 text-[12px] font-semibold text-pl-warn">{notice}</p>
        )}

        <p className="mt-[22px] text-[10.5px] leading-[1.5] text-pl-dim">
          Продолжая, принимаешь{' '}
          <span className="text-pl-mut underline">условия</span> и{' '}
          <span className="text-pl-mut underline">политику</span>.
        </p>
      </div>
    </PLScreen>
  )
}
