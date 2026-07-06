import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'

import { authErrorMessage, leagueAuthApi } from '@/lib/api/leagueAuth'

import { PLButton, PLScreen, BackButton } from '@/league/ui'

/** Format up to 10 RU digits as "905 123-45-67". */
function formatRu(digits: string): string {
  const d = digits.slice(0, 10)
  const p = [d.slice(0, 3), d.slice(3, 6), d.slice(6, 8), d.slice(8, 10)]
  let out = p[0]
  if (p[1]) out += ' ' + p[1]
  if (p[2]) out += '-' + p[2]
  if (p[3]) out += '-' + p[3]
  return out
}

export function LeaguePhonePage() {
  const navigate = useNavigate()
  const [digits, setDigits] = useState('')
  const [error, setError] = useState('')

  const valid = digits.length === 10
  const display = useMemo(() => formatRu(digits), [digits])

  const { mutate, isPending } = useMutation({
    mutationFn: () => leagueAuthApi.requestCode(`+7${digits}`),
    onSuccess: (res) => {
      navigate('/league/otp', {
        state: {
          phone: res.phone,
          expiresIn: res.expires_in,
          resendIn: res.resend_in,
          devCode: res.dev_code ?? null,
        },
      })
    },
    onError: (err) => setError(authErrorMessage(err, 'Не удалось отправить код')),
  })

  const submit = () => {
    if (!valid || isPending) return
    setError('')
    mutate()
  }

  return (
    <PLScreen>
      <BackButton onClick={() => navigate('/league')} />

      <div className="pl-fade-up">
        <h1 className="text-[24px] font-extrabold leading-tight">Твой номер</h1>
        <p className="mt-1.5 mb-[26px] text-[13.5px] leading-[1.5] text-pl-mut">
          Пришлём SMS с кодом подтверждения.
        </p>

        <div className="mb-[22px] flex gap-2.5">
          <div className="flex items-center gap-[7px] rounded-pl border border-pl-line bg-pl-surface2 px-[13px] py-[15px] text-[15px] font-bold">
            <span aria-hidden>🇷🇺</span> +7
          </div>
          <label className="pl-focus-ring flex flex-1 items-center rounded-pl border border-pl-line bg-pl-surface2 px-3.5 py-[15px]">
            <input
              autoFocus
              type="tel"
              inputMode="numeric"
              value={display}
              onChange={(e) => setDigits(e.target.value.replace(/\D/g, '').slice(0, 10))}
              onKeyDown={(e) => e.key === 'Enter' && submit()}
              placeholder="905 123-45-67"
              className="w-full bg-transparent text-[16px] font-bold tracking-[.02em] text-pl-tx outline-none placeholder:font-medium placeholder:text-pl-dim"
            />
          </label>
        </div>

        <PLButton onClick={submit} loading={isPending} disabled={!valid}>
          Получить код
        </PLButton>

        {error && <p className="mt-3 text-center text-[12px] font-semibold text-pl-bad">{error}</p>}

        <p className="mt-4 text-center text-[11px] leading-[1.5] text-pl-dim">
          Номер нужен для входа и уведомлений о матчдэях.
        </p>
      </div>
    </PLScreen>
  )
}
