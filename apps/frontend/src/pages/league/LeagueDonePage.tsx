import { useEffect } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { CheckIcon } from '@/league/icons'
import { BRAND, darken } from '@/league/theme'
import { PLScreen } from '@/league/ui'

interface DoneState {
  leagueName: string
  level: string
  brand: string
}

export function LeagueDonePage() {
  const navigate = useNavigate()
  const state = useLocation().state as DoneState | null

  useEffect(() => {
    if (!state?.leagueName) navigate('/league/home', { replace: true })
  }, [state, navigate])

  const brand = state?.brand ?? BRAND

  return (
    <PLScreen background={`linear-gradient(165deg, ${brand} 0%, ${darken(brand, 0.7)} 100%)`}>
      <div className="flex flex-1 flex-col items-center justify-center text-center text-white pl-fade-up">
        <div className="mb-6 flex h-[82px] w-[82px] items-center justify-center rounded-[26px] bg-white/[0.16]">
          <CheckIcon size={40} strokeWidth={2.4} />
        </div>

        <h1 className="pl-display text-[28px] font-bold">Ты в игре!</h1>
        <p className="mt-2.5 max-w-[300px] text-[14px] leading-[1.5] text-white/85">
          Вступил в <b>{state?.leagueName}</b>, уровень <b>{state?.level}</b>. Записывайся на
          ближайший матчдэй.
        </p>

        <button
          onClick={() => navigate('/league/home', { replace: true })}
          className="mt-8 w-full rounded-pl bg-white py-[15px] text-[15px] font-extrabold transition active:scale-[.985]"
          style={{ color: brand }}
        >
          На главную лиги
        </button>
      </div>
    </PLScreen>
  )
}
