import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { authErrorMessage, leagueAuthApi } from '@/lib/api/leagueAuth'

import { CameraIcon, PinIcon, PlusIcon } from '@/league/icons'
import { PLButton, PLScreen } from '@/league/ui'

export function LeagueProfilePage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [name, setName] = useState('')
  const [city, setCity] = useState('')
  const [error, setError] = useState('')

  const { data: me } = useQuery({
    queryKey: ['league', 'me'],
    queryFn: leagueAuthApi.me,
    staleTime: 60_000,
  })

  // Prefill from an existing (partial) account, if any.
  useEffect(() => {
    if (!me) return
    const full = [me.first_name, me.last_name].filter(Boolean).join(' ')
    setName((prev) => (prev ? prev : full && full !== 'User' ? full : ''))
    setCity((prev) => (prev ? prev : me.city ?? ''))
  }, [me])

  const save = useMutation({
    mutationFn: () => {
      const [first, ...rest] = name.trim().split(/\s+/)
      return leagueAuthApi.updateProfile({
        first_name: first,
        last_name: rest.length ? rest.join(' ') : null,
        city: city.trim(),
      })
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['league'] })
      navigate('/league/role', { replace: true })
    },
    onError: (err) => setError(authErrorMessage(err, 'Не удалось сохранить')),
  })

  const valid = name.trim().length >= 2 && city.trim().length >= 2

  return (
    <PLScreen>
      <div className="pl-fade-up">
        {/* Progress · step 1 of the onboarding */}
        <div className="mb-[22px] flex items-center gap-3 pt-2">
          <div className="h-[5px] flex-1 overflow-hidden rounded-full bg-pl-surface3">
            <div className="h-full w-1/3 rounded-full bg-pl-brand" />
          </div>
          <span className="text-[11px] font-bold text-pl-mut">1 / 3</span>
        </div>

        <h1 className="text-[24px] font-extrabold leading-tight">О тебе</h1>
        <p className="mt-1.5 mb-6 text-[13.5px] leading-[1.5] text-pl-mut">
          Как тебя видят соперники в таблице.
        </p>

        {/* Avatar upload (photo upload comes later) */}
        <div className="mb-[22px] flex flex-col items-center">
          <div className="relative flex h-[78px] w-[78px] items-center justify-center rounded-full border border-dashed border-pl-line2 bg-pl-surface2 text-pl-dim">
            <CameraIcon size={26} />
            <div className="absolute -bottom-0.5 -right-0.5 flex h-[26px] w-[26px] items-center justify-center rounded-full border-[3px] border-pl-surface bg-pl-brand text-white">
              <PlusIcon size={15} />
            </div>
          </div>
        </div>

        <div className="mb-[22px] flex flex-col gap-2.5">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Имя и фамилия"
            className="rounded-pl-md border border-pl-line bg-pl-surface2 px-3.5 py-[14px] text-[15px] font-bold text-pl-tx outline-none placeholder:font-medium placeholder:text-pl-dim focus:border-pl-brand"
          />
          <div className="flex items-center gap-2.5 rounded-pl-md border border-pl-line bg-pl-surface2 px-3.5 py-[14px] text-pl-mut focus-within:border-pl-brand">
            <PinIcon size={18} />
            <input
              value={city}
              onChange={(e) => setCity(e.target.value)}
              placeholder="Город"
              className="flex-1 bg-transparent text-[14px] text-pl-tx outline-none placeholder:text-pl-dim"
            />
          </div>
        </div>

        <PLButton onClick={() => save.mutate()} loading={save.isPending} disabled={!valid}>
          Далее
        </PLButton>

        {error && <p className="mt-3 text-center text-[12px] font-semibold text-pl-bad">{error}</p>}
      </div>
    </PLScreen>
  )
}
