import { useCallback, useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { usersApi } from '@/lib/api'
import { tg } from '@/lib/telegram'
import { cn } from '@/lib/utils'
import { BRAND_NAME, isBloom } from '@/lib/theme'
import { BloomLogo } from '@/components/bloom/Ornaments'
import { GenderPicker, type Gender } from '@/components/bloom/MixedRegistration'
import { BloomButton } from '@/components/bloom/BloomActionBar'
import { tr } from '@/i18n'
import { LanguageSwitcher } from '@/components/LanguageSwitcher'

function useBackButton(onBack: () => void, show: boolean) {
  useEffect(() => {
    if (!show) return
    const webapp = tg()
    const backButton = webapp?.BackButton
    if (!webapp || !backButton) return
    const ok =
      typeof backButton.onClick === 'function' &&
      typeof backButton.offClick === 'function' &&
      typeof backButton.show === 'function' &&
      typeof backButton.hide === 'function'
    if (!ok) return
    backButton.onClick(onBack)
    backButton.show()
    return () => {
      try {
        backButton.offClick(onBack)
        backButton.hide()
      } catch {
        /* ignore */
      }
    }
  }, [onBack, show])
}

type Level = 'D-' | 'D' | 'D+' | 'C-' | 'C' | 'C+'
type Step = 'welcome' | 'pick' | 'survey' | 'result' | 'gender'

const LEVEL_OPTIONS: { level: Level; short: string }[] = [
  { level: 'D-', short: 'Никогда не играл' },
  { level: 'D', short: 'Знаю правила, держу мяч в игре' },
  { level: 'D+', short: 'Уверенно бью справа/слева, играю от стекла' },
  { level: 'C-', short: 'Перехожу к атаке, играю с лёта' },
  { level: 'C', short: 'Меняю темп, бью бахаду от стекла' },
  { level: 'C+', short: 'Дропшот, вибора, контроль вращения' },
]

const SURVEY_OPTIONS: { level: Level; text: string }[] = [
  { level: 'D-', text: 'Никогда не играл' },
  { level: 'D', text: 'Знаю правила игры. Могу держать мяч в игре. Он не всегда летит туда, куда я хочу' },
  { level: 'D+', text: 'Уверенно бью справа/слева. Иногда выхожу к сетке. Играю от стекла.' },
  { level: 'C-', text: 'Перехожу от обороны к атаке. Играю мячи с лета. Бью бандеху.' },
  { level: 'C', text: 'Меняю темп игры. Бью бахаду от стекла, уверенная игра с лёта. Порой играю на деньги.' },
  { level: 'C+', text: 'Могу сделать дропшот у сетки. Вибора — любимый атакующий удар. Контролирую вращение мяча. Перестал играть на деньги.' },
]

export function OnboardingPage({
  onComplete,
  onLevelSaved,
  mode = 'full',
  askGender = false,
}: {
  onComplete: () => void
  onLevelSaved?: () => void
  /** 'gender': level was chosen before, only the gender step is shown (Bloom). */
  mode?: 'full' | 'gender'
  askGender?: boolean
}) {
  const queryClient = useQueryClient()
  const [step, setStep] = useState<Step>(mode === 'gender' ? 'gender' : 'welcome')
  const [selected, setSelected] = useState<Level | null>(null)
  const goWelcome = useCallback(() => setStep('welcome'), [])
  const goSurvey = useCallback(() => setStep('survey'), [])

  const { mutate: saveLevel, isPending } = useMutation({
    mutationFn: (level: Level) => usersApi.updateMe({ level }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['me'] })
      if (askGender) {
        onLevelSaved?.()
        setStep('gender')
      } else {
        onComplete()
      }
    },
  })
  const { mutate: saveGender, isPending: isSavingGender } = useMutation({
    mutationFn: (gender: Gender) => usersApi.updateMe({ gender }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['me'] })
      onComplete()
    },
  })

  function handleSave() {
    if (selected) saveLevel(selected)
  }

  return (
    <div className="min-h-screen bg-tg-bg max-w-md mx-auto flex flex-col" style={{ paddingTop: 'var(--tg-content-top-padding)' }}>
      {step === 'welcome' && <WelcomeStep onKnow={() => setStep('pick')} onHelp={() => setStep('survey')} />}
      {step === 'pick' && (
        <PickStep
          selected={selected}
          onSelect={setSelected}
          onBack={goWelcome}
          onContinue={handleSave}
          isPending={isPending}
        />
      )}
      {step === 'survey' && (
        <SurveyStep
          selected={selected}
          onSelect={setSelected}
          onBack={goWelcome}
          onContinue={() => setStep('result')}
        />
      )}
      {step === 'gender' && <GenderStep onSave={(g) => saveGender(g)} isPending={isSavingGender} />}
      {step === 'result' && (
        <ResultStep
          level={selected!}
          onBack={goSurvey}
          onContinue={handleSave}
          isPending={isPending}
        />
      )}
    </div>
  )
}

function WelcomeStep({ onKnow, onHelp }: { onKnow: () => void; onHelp: () => void }) {
  return (
    <div className="relative flex-1 flex flex-col px-6 pt-16 pb-8">
      <LanguageSwitcher compact className="absolute top-4 right-4" />
      {isBloom && (
        <div className="flex justify-center -mt-6">
          <BloomLogo width={210} />
        </div>
      )}
      <div className="flex-1 flex flex-col justify-center">
        <p className="text-tg-muted text-sm font-semibold mb-2">{tr('Добро пожаловать в {brand}', { brand: BRAND_NAME })}</p>
        <h1 className="text-tg-text font-extrabold text-[28px] leading-tight mb-3">{tr('Какой у вас уровень игры?')}</h1>
        <p className="text-tg-muted text-sm leading-relaxed">
          {tr('Уровень нужен для подбора турниров и партнёров. Вы сможете изменить его позже в профиле.')}
        </p>
      </div>
      <div className="flex flex-col gap-3 mt-8">
        <button
          onClick={onKnow}
          className="w-full bg-tg-accent text-tg-btn-text font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70"
        >
          {tr('Знаю свой уровень')}
        </button>
        <button
          onClick={onHelp}
          className="w-full bg-transparent border border-tg-accent text-tg-accent font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70"
        >
          {tr('Помогите определить')}
        </button>
      </div>
    </div>
  )
}

function PickStep({
  selected,
  onSelect,
  onBack,
  onContinue,
  isPending,
}: {
  selected: Level | null
  onSelect: (l: Level) => void
  onBack: () => void
  onContinue: () => void
  isPending: boolean
}) {
  useBackButton(onBack, true)
  return (
    <div className="flex-1 flex flex-col px-6 pt-8 pb-8">
      <h1 className="bloom-title text-tg-text font-extrabold text-2xl leading-tight mb-6">{tr('Выберите уровень')}</h1>
      <div className="flex flex-col flex-1">
        {LEVEL_OPTIONS.map((opt, idx) => (
          <div key={opt.level}>
            <button
              onClick={() => onSelect(opt.level)}
              className={cn(
                'w-full flex items-start gap-3 py-3.5 text-left transition-colors',
              )}
            >
              <div className={cn(
                'w-5 h-5 rounded-full border-2 flex-shrink-0 flex items-center justify-center mt-0.5',
                selected === opt.level ? 'border-tg-accent' : 'border-tg-muted/50',
              )}>
                {selected === opt.level && <div className="w-2.5 h-2.5 rounded-full bg-tg-accent" />}
              </div>
              <div className="flex-1 min-w-0">
                <span className={cn(
                  'text-[15px] leading-snug',
                  selected === opt.level ? 'text-tg-text font-medium' : 'text-tg-muted',
                )}>
                  {tr(opt.short)}
                </span>
              </div>
            </button>
            {idx < LEVEL_OPTIONS.length - 1 && <div className="border-t border-[rgba(142,142,147,0.2)]" />}
          </div>
        ))}
      </div>
      <button
        onClick={onContinue}
        disabled={!selected || isPending}
        className="w-full bg-tg-accent text-tg-btn-text font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mt-4"
      >
        {isPending ? tr('Сохранение...') : tr('Продолжить')}
      </button>
    </div>
  )
}

function SurveyStep({
  selected,
  onSelect,
  onBack,
  onContinue,
}: {
  selected: Level | null
  onSelect: (l: Level) => void
  onBack: () => void
  onContinue: () => void
}) {
  useBackButton(onBack, true)
  return (
    <div className="flex-1 flex flex-col px-6 pt-8 pb-8">
      <h1 className="text-tg-text font-extrabold text-xl leading-tight mb-6">
        {tr('Выберите одно утверждение, которое лучше всего описывает вашу игру:')}
      </h1>
      <div className="flex flex-col flex-1 overflow-y-auto">
        {SURVEY_OPTIONS.map((opt, idx) => (
          <div key={opt.level}>
            <button
              onClick={() => onSelect(opt.level)}
              className="w-full flex items-start gap-3 py-4 text-left transition-colors"
            >
              <div className={cn(
                'w-5 h-5 rounded-full border-2 flex-shrink-0 flex items-center justify-center mt-0.5',
                selected === opt.level ? 'border-tg-accent' : 'border-tg-muted/50',
              )}>
                {selected === opt.level && <div className="w-2.5 h-2.5 rounded-full bg-tg-accent" />}
              </div>
              <span className={cn(
                'text-sm leading-relaxed',
                selected === opt.level ? 'text-tg-text font-medium' : 'text-tg-muted',
              )}>
                {tr(opt.text)}
              </span>
            </button>
            {idx < SURVEY_OPTIONS.length - 1 && <div className="border-t border-[rgba(142,142,147,0.2)]" />}
          </div>
        ))}
      </div>
      <button
        onClick={onContinue}
        disabled={!selected}
        className="w-full bg-tg-accent text-tg-btn-text font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50 mt-4"
      >
        {tr('Далее')}
      </button>
    </div>
  )
}

function ResultStep({
  level,
  onBack,
  onContinue,
  isPending,
}: {
  level: Level
  onBack: () => void
  onContinue: () => void
  isPending: boolean
}) {
  useBackButton(onBack, true)
  const desc = LEVEL_OPTIONS.find((o) => o.level === level)?.short ?? ''
  return (
    <div className="flex-1 flex flex-col px-6 pt-16 pb-8">
      <div className="flex-1 flex flex-col items-center justify-center">
        <p className="text-tg-muted text-sm font-semibold mb-4">{tr('Ваш уровень')}</p>
        <div className="w-24 h-24 rounded-full bg-gradient-to-br from-tg-accent2 to-tg-accent flex items-center justify-center mb-4">
          <span className="text-tg-btn-text font-extrabold text-3xl">{level}</span>
        </div>
        <p className="text-tg-text text-center text-sm leading-relaxed max-w-[280px]">{tr(desc)}</p>
      </div>
      <div className="flex flex-col gap-3 mt-4">
        <button
          onClick={onContinue}
          disabled={isPending}
          className="w-full bg-tg-accent text-tg-btn-text font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50"
        >
          {isPending ? tr('Сохранение...') : tr('Продолжить')}
        </button>
        <button
          onClick={onBack}
          disabled={isPending}
          className="w-full bg-transparent border border-tg-accent text-tg-accent font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50"
        >
          {tr('Пройти опрос заново')}
        </button>
      </div>
    </div>
  )
}

function GenderStep({ onSave, isPending }: { onSave: (g: Gender) => void; isPending: boolean }) {
  const [gender, setGender] = useState<Gender | null>(null)
  return (
    <div className="relative flex-1 flex flex-col px-6 pt-16 pb-8">
      <LanguageSwitcher compact className="absolute top-4 right-4" />
      {isBloom && (
        <div className="flex justify-center -mt-6">
          <BloomLogo width={210} />
        </div>
      )}
      <div className="flex-1 flex flex-col justify-center">
        <h1 className="text-tg-text font-extrabold text-[28px] leading-tight mb-3">{tr('Укажите пол')}</h1>
        <p className="text-tg-muted text-sm leading-relaxed mb-6">
          {tr('Нужен для турниров с микс-парами, где в каждой паре девушка и парень.')}
        </p>
        <GenderPicker value={gender} onChange={setGender} disabled={isPending} />
      </div>
      <BloomButton onClick={() => gender && onSave(gender)} disabled={!gender || isPending} className="mt-8">
        {isPending ? tr('Сохранение...') : tr('Готово')}
      </BloomButton>
    </div>
  )
}
