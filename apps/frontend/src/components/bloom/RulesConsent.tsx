import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { rulesApi } from '@/lib/api'
import { cn } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { tr } from '@/i18n'

/** Text of the club rules; empty until an admin writes them. */
export function useRules(): string {
  const { data } = useQuery({
    queryKey: ['rules'],
    queryFn: rulesApi.get,
    staleTime: 60_000,
    enabled: isBloom,
  })
  return data ?? ''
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
