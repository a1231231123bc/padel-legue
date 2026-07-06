import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'

import { authErrorMessage, leagueAuthApi } from '@/lib/api/leagueAuth'

import { TargetIcon } from '@/league/icons'
import { hexA, LEVELS } from '@/league/theme'
import { PLButton, PLScreen, BackButton } from '@/league/ui'

export function LeagueLevelPage() {
  const navigate = useNavigate()
  const [selected, setSelected] = useState('C-') // sensible default, per design
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const save = useMutation({
    mutationFn: () => leagueAuthApi.updateProfile({ level: selected }),
    onSuccess: () => navigate('/league/join', { state: { level: selected } }),
    onError: (err) => setError(authErrorMessage(err, 'Не удалось сохранить уровень')),
  })

  return (
    <PLScreen>
      <BackButton onClick={() => navigate('/league/role')} />

      <div className="pl-fade-up">
        <div className="mb-5 flex items-center gap-3">
          <div className="h-[5px] flex-1 overflow-hidden rounded-full bg-pl-surface3">
            <div className="h-full w-full rounded-full bg-pl-brand" />
          </div>
          <span className="text-[11px] font-bold text-pl-mut">3 / 3</span>
        </div>

        <h1 className="text-[23px] font-extrabold leading-tight">Твой уровень</h1>
        <p className="mt-1.5 mb-[22px] text-[13px] leading-[1.5] text-pl-mut">
          Подберём дивизион. Изменить можно позже.
        </p>

        <div className="mb-3.5 grid grid-cols-3 gap-2.5">
          {LEVELS.map(({ code, color, label }) => {
            const active = selected === code
            return (
              <button
                key={code}
                onClick={() => setSelected(code)}
                className="flex h-[72px] flex-col items-center justify-center rounded-pl-md border transition"
                style={{
                  background: active ? hexA(color, 0.16) : 'var(--pl-surface2)',
                  borderColor: active ? color : 'var(--pl-line)',
                  borderWidth: active ? 1.5 : 1,
                  boxShadow: active ? `0 0 0 3px ${hexA(color, 0.14)}` : 'none',
                }}
              >
                <span className="pl-display text-[23px] font-bold" style={{ color }}>
                  {code}
                </span>
                <span className="mt-[3px] text-[10px] text-pl-mut">{label}</span>
              </button>
            )
          })}
        </div>

        <button
          onClick={() => setNotice('Опросник на 5 вопросов скоро — пока выбери уровень вручную.')}
          className="mb-4 flex w-full items-center justify-center gap-2 rounded-pl-md border border-pl-line2 px-4 py-3 text-[13px] font-bold text-pl-tx transition active:scale-[.99]"
        >
          <TargetIcon size={16} /> Не уверен? 5 вопросов
        </button>

        <PLButton onClick={() => save.mutate()} loading={save.isPending}>
          Далее
        </PLButton>

        {notice && <p className="mt-3 text-center text-[12px] font-semibold text-pl-warn">{notice}</p>}
        {error && <p className="mt-3 text-center text-[12px] font-semibold text-pl-bad">{error}</p>}
      </div>
    </PLScreen>
  )
}
