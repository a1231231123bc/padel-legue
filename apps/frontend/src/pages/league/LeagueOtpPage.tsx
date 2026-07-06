import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { authErrorMessage, leagueAuthApi } from '@/lib/api/leagueAuth'
import { setTokens } from '@/lib/leagueSession'

import { PLButton, PLScreen, BackButton } from '@/league/ui'

interface OtpState {
  phone: string
  expiresIn: number
  resendIn: number
  devCode: string | null
}

const LEN = 4

/** "+79051234567" → "+7 905 123-45-67". */
function prettyPhone(phone: string): string {
  const m = /^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/.exec(phone)
  if (!m) return phone
  return `+7 ${m[1]} ${m[2]}-${m[3]}-${m[4]}`
}

export function LeagueOtpPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const state = useLocation().state as OtpState | null

  const [digits, setDigits] = useState<string[]>(Array(LEN).fill(''))
  const [error, setError] = useState('')
  const [resendLeft, setResendLeft] = useState(state?.resendIn ?? 30)
  const [devCode, setDevCode] = useState(state?.devCode ?? null)
  const inputs = useRef<Array<HTMLInputElement | null>>([])

  // Guard: reached without going through the phone step.
  useEffect(() => {
    if (!state?.phone) navigate('/league/phone', { replace: true })
  }, [state, navigate])

  // Resend countdown.
  useEffect(() => {
    if (resendLeft <= 0) return
    const t = window.setInterval(() => setResendLeft((s) => (s > 0 ? s - 1 : 0)), 1000)
    return () => window.clearInterval(t)
  }, [resendLeft])

  const code = digits.join('')

  const verify = useMutation({
    mutationFn: () => leagueAuthApi.verifyCode(state!.phone, code),
    onSuccess: (res) => {
      setTokens(res.tokens.access_token, res.tokens.refresh_token)
      queryClient.invalidateQueries({ queryKey: ['league'] })
      navigate(res.user.profile_complete ? '/league/home' : '/league/profile', {
        replace: true,
      })
    },
    onError: (err) => {
      setError(authErrorMessage(err, 'Неверный код'))
      setDigits(Array(LEN).fill(''))
      inputs.current[0]?.focus()
    },
  })

  const resend = useMutation({
    mutationFn: () => leagueAuthApi.requestCode(state!.phone),
    onSuccess: (res) => {
      setResendLeft(res.resend_in)
      setDevCode(res.dev_code ?? null)
      setError('')
    },
    onError: (err) => setError(authErrorMessage(err, 'Не удалось отправить код')),
  })

  // Auto-submit once all cells are filled.
  useEffect(() => {
    if (code.length === LEN && !verify.isPending) verify.mutate()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code])

  const setCell = (i: number, v: string) => {
    const clean = v.replace(/\D/g, '')
    if (!clean) {
      setDigits((d) => d.map((x, idx) => (idx === i ? '' : x)))
      return
    }
    setError('')
    setDigits((d) => {
      const next = [...d]
      // Support pasting several digits at once.
      clean.split('').forEach((ch, k) => {
        if (i + k < LEN) next[i + k] = ch
      })
      return next
    })
    const nextIdx = Math.min(i + clean.length, LEN - 1)
    inputs.current[nextIdx]?.focus()
  }

  const onKeyDown = (i: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !digits[i] && i > 0) {
      inputs.current[i - 1]?.focus()
    }
  }

  const fillDev = () => {
    if (!devCode) return
    setDigits(devCode.slice(0, LEN).padEnd(LEN, '').split('').map((c) => c || ''))
  }

  const phone = state?.phone ?? ''
  const timer = useMemo(() => {
    const m = Math.floor(resendLeft / 60)
    const s = String(resendLeft % 60).padStart(2, '0')
    return `${m}:${s}`
  }, [resendLeft])

  return (
    <PLScreen>
      <BackButton onClick={() => navigate('/league/phone')} />

      <div className="pl-fade-up">
        <h1 className="text-[24px] font-extrabold leading-tight">Код из SMS</h1>
        <p className="mt-1.5 mb-[26px] text-[13.5px] leading-[1.5] text-pl-mut">
          Отправили на <b className="text-pl-tx">{prettyPhone(phone)}</b>.{' '}
          <button
            onClick={() => navigate('/league/phone')}
            className="font-bold text-pl-brand"
          >
            Изменить
          </button>
        </p>

        <div className="mb-[22px] flex gap-2.5">
          {digits.map((d, i) => {
            const active = i === code.length
            return (
              <input
                key={i}
                ref={(el) => (inputs.current[i] = el)}
                value={d}
                onChange={(e) => setCell(i, e.target.value)}
                onKeyDown={(e) => onKeyDown(i, e)}
                onFocus={(e) => e.target.select()}
                inputMode="numeric"
                maxLength={LEN}
                autoFocus={i === 0}
                className={`pl-display h-14 min-w-0 flex-1 rounded-pl border bg-pl-surface2 text-center text-[24px] font-bold text-pl-tx outline-none transition ${
                  active || d ? 'pl-focus-ring' : 'border-pl-line'
                }`}
              />
            )
          })}
        </div>

        <PLButton onClick={() => verify.mutate()} loading={verify.isPending} disabled={code.length !== LEN}>
          Подтвердить
        </PLButton>

        {error && <p className="mt-3 text-center text-[12px] font-semibold text-pl-bad">{error}</p>}

        <div className="mt-[18px] text-center text-[12.5px] text-pl-dim">
          {resendLeft > 0 ? (
            <>
              Повторить код через <b className="text-pl-mut">{timer}</b>
            </>
          ) : (
            <button
              onClick={() => resend.mutate()}
              disabled={resend.isPending}
              className="font-bold text-pl-brand disabled:opacity-50"
            >
              Отправить код снова
            </button>
          )}
        </div>

        {devCode && (
          <button
            onClick={fillDev}
            className="mx-auto mt-4 block rounded-pl-md border border-dashed border-pl-line2 px-3 py-2 text-[11px] font-semibold text-pl-mut"
          >
            dev: подставить код {devCode}
          </button>
        )}
      </div>
    </PLScreen>
  )
}
