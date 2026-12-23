import { useMutation, useQueryClient } from '@tanstack/react-query'
import { TreePalm } from 'lucide-react'
import { usersApi } from '@/lib/api'
import type { ThemeScope } from '@/lib/api/users'
import { cn } from '@/lib/utils'
import { tr } from '@/i18n'

const OPTIONS: { scope: ThemeScope; label: string; note: string }[] = [
  { scope: 'off', label: 'Выключена', note: 'Сейчас у всех обычный вид' },
  { scope: 'me', label: 'Только мне', note: 'Сейчас её видите только вы' },
  { scope: 'all', label: 'Всем', note: 'Сейчас её видят все игроки' },
]

/** Who sees the holiday theme. Shown only to those the server lets switch it. */
export function HolidayThemeSwitch({ scope, className }: { scope: ThemeScope; className?: string }) {
  const queryClient = useQueryClient()
  const { mutate, isPending, isError } = useMutation({
    mutationFn: usersApi.switchTheme,
    onSuccess: (me) => queryClient.setQueryData(['me'], me),
  })
  const current = OPTIONS.find((o) => o.scope === scope) ?? OPTIONS[0]

  return (
    <div className={cn('bg-tg-card border border-tg-border rounded-[14px] px-4 py-3', className)}>
      <div className="flex items-center gap-3">
        <span className="w-6 h-6 flex items-center justify-center text-tg-accent">
          <TreePalm className="w-5 h-5" strokeWidth={1.8} />
        </span>
        <div className="flex-1 min-w-0">
          <p className="text-tg-text font-semibold text-[15px]">{tr('Тема «Рождество в Дубае»')}</p>
          <p className={cn('text-xs mt-0.5', isError ? 'text-red-500' : 'text-tg-muted')}>
            {isError ? tr('Не получилось переключить, попробуйте ещё раз') : tr(current.note)}
          </p>
        </div>
      </div>
      <div
        role="radiogroup"
        aria-label={tr('Тема «Рождество в Дубае»')}
        className="mt-3 flex p-0.5 rounded-full border border-tg-border bg-[color:var(--bloom-deep)]"
      >
        {OPTIONS.map((o) => {
          const active = o.scope === scope
          return (
            <button
              key={o.scope}
              type="button"
              role="radio"
              aria-checked={active}
              disabled={isPending}
              onClick={() => {
                if (active) return
                window.Telegram?.WebApp?.HapticFeedback?.selectionChanged()
                mutate(o.scope)
              }}
              className={cn(
                'flex-1 h-9 rounded-full text-[13px] font-bold transition-colors',
                active ? 'bg-[color:var(--bloom-fill)] text-[color:var(--bloom-on-accent)]' : 'text-tg-muted',
              )}
            >
              {tr(o.label)}
            </button>
          )
        })}
      </div>
    </div>
  )
}
