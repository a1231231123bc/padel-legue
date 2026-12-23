import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Zap } from 'lucide-react'
import { BloomSwitch } from '@/components/bloom/TournamentOptions'
import { usersApi } from '@/lib/api'
import { isBloom } from '@/lib/theme'
import { cn } from '@/lib/utils'
import { tr } from '@/i18n'

/** An admin's own switch: off, the app treats them as a regular player. */
export function GodModeSwitch({ on, className }: { on: boolean; className?: string }) {
  const queryClient = useQueryClient()
  const { mutate, isPending, isError } = useMutation({
    mutationFn: (god_mode: boolean) => usersApi.updateMe({ god_mode }),
    onSuccess: (me) => queryClient.setQueryData(['me'], me),
  })

  return (
    <div
      className={cn(
        'flex items-center gap-3 px-4 py-2.5',
        isBloom
          ? 'bg-[color:var(--bloom-card)] border border-[color:var(--bloom-border)] rounded-[14px]'
          : 'bg-[rgba(255,255,255,0.01)] border border-[rgba(142,142,147,0.3)] rounded-tg',
        className,
      )}
    >
      <span className={cn('w-6 h-6 flex items-center justify-center', isBloom ? 'text-[color:var(--bloom-accent)]' : 'text-tg-muted')}>
        <Zap className="w-4 h-4" strokeWidth={2} />
      </span>
      <div className="flex-1 min-w-0">
        <p className={cn('text-tg-text font-semibold', isBloom ? 'text-[15px]' : 'text-sm')}>{tr('Режим бога')}</p>
        <p className={cn('text-xs mt-0.5', isError ? 'text-red-500' : 'text-tg-muted')}>
          {isError
            ? tr('Не получилось переключить, попробуйте ещё раз')
            : on
              ? tr('Включён: у вас права админа')
              : tr('Выключен: вы обычный игрок')}
        </p>
      </div>
      <BloomSwitch checked={on} label={tr('Режим бога')} onChange={(v) => !isPending && mutate(v)} />
    </div>
  )
}
