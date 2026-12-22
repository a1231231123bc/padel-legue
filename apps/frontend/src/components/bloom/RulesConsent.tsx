import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { rulesApi, type RulesTexts } from '@/lib/api'
import { BLOOM_RULES } from '@/lib/bloomRules'
import { cn } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { getLang, tr } from '@/i18n'

/** Club rules in both languages; `texts` is undefined until they are loaded. */
export function useRulesTexts() {
  const { data, isError } = useQuery({
    queryKey: ['rules'],
    queryFn: rulesApi.get,
    staleTime: 60_000,
    enabled: isBloom,
  })
  const texts: RulesTexts | undefined = data && {
    ru: data.ru ?? BLOOM_RULES.ru,
    en: data.en ?? BLOOM_RULES.en,
  }
  return { texts, isError }
}

/** Rules in the app's language, or in the other one if that text is empty. */
export function useRules(): string {
  const { texts } = useRulesTexts()
  if (!texts) return ''
  return getLang() === 'en' ? texts.en || texts.ru : texts.ru || texts.en
}

/** "By signing up you agree to the rules", shown once there are rules to open. */
export function RulesConsent({ paying = false, className }: { paying?: boolean; className?: string }) {
  const rules = useRules()
  if (!rules) return null
  return (
    <p className={cn('text-tg-muted text-xs text-center leading-snug', className)}>
      {paying ? tr('Оплачивая турнир, вы соглашаетесь с') : tr('Записываясь на турнир, вы соглашаетесь с')}{' '}
      <Link to="/rules" className="text-tg-accent font-semibold underline underline-offset-2">
        {tr('правилами')}
      </Link>
    </p>
  )
}
