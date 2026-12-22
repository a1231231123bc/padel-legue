import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { rulesApi, usersApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { tr } from '@/i18n'

const RULES_MAX_LENGTH = 20_000

export function RulesPage() {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<string | null>(null)

  const { data: me } = useQuery({ queryKey: ['me'], queryFn: usersApi.me, staleTime: 5 * 60_000 })
  const { data: rules, isLoading, isError } = useQuery({ queryKey: ['rules'], queryFn: rulesApi.get, staleTime: 60_000 })
  const isAdmin = me?.role === 'admin' || me?.role === 'superadmin'

  const { mutate: save, isPending, isError: isSaveError } = useMutation({
    mutationFn: rulesApi.save,
    onSuccess: (text) => {
      queryClient.setQueryData(['rules'], text)
      setDraft(null)
    },
  })

  if (isLoading) return <PageSpinner />

  return (
    <div className="pb-6">
      <PageHeader title={tr('Правила')} backTo="" />

      <div className="px-4">
        {draft !== null ? (
          <>
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={16}
              maxLength={RULES_MAX_LENGTH}
              aria-label={tr('Текст правил')}
              placeholder={tr('Напишите правила: запись, отказ, опоздания, поведение на корте')}
              className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
            />
            <p className="text-tg-muted text-xs mt-1 mb-4 leading-snug">
              {tr('Игроки увидят ссылку на правила при записи на турнир. Если текст пустой, ссылки не будет.')}
            </p>
            {isSaveError && <p className="text-red-400 text-sm mb-3">{tr('Не удалось сохранить. Попробуйте ещё раз.')}</p>}
            <div className="flex gap-3">
              <button
                onClick={() => setDraft(null)}
                disabled={isPending}
                className="flex-1 border border-tg-border text-tg-text font-bold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50"
              >
                {tr('Отмена')}
              </button>
              <button
                onClick={() => save(draft)}
                disabled={isPending}
                className="flex-1 bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70 disabled:opacity-50"
              >
                {isPending ? tr('Сохранение...') : tr('Сохранить')}
              </button>
            </div>
          </>
        ) : (
          <>
            <p className={rules
              ? 'text-tg-text text-sm leading-relaxed whitespace-pre-line break-words'
              : 'text-tg-muted text-sm'}
            >
              {isError ? tr('Не удалось загрузить правила.') : rules || tr('Правил пока нет.')}
            </p>
            {isAdmin && !isError && (
              <button
                onClick={() => setDraft(rules ?? '')}
                className="w-full mt-6 bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70"
              >
                {rules ? tr('Изменить правила') : tr('Написать правила')}
              </button>
            )}
          </>
        )}
      </div>
    </div>
  )
}
