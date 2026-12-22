import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { rulesApi, usersApi, type RulesTexts } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { useRules, useRulesTexts } from '@/components/bloom/RulesConsent'
import { cn } from '@/lib/utils'
import { tr } from '@/i18n'

const RULES_MAX_LENGTH = 20_000

/** Lines starting with "- " form a list; the line right before a list is its heading. */
function RulesText({ text }: { text: string }) {
  const lines = text.split('\n').map((line) => line.trim())
  const isItem = (line: string | undefined) => !!line && /^[-•] /.test(line)
  return (
    <div className="text-tg-text text-sm leading-relaxed break-words">
      {lines.map((line, i) => {
        if (!line) return null
        if (isItem(line)) {
          return (
            <div key={i} className="flex gap-2 mb-2">
              <span className="text-tg-accent" aria-hidden>•</span>
              <span className="min-w-0">{line.slice(2)}</span>
            </div>
          )
        }
        const isHeading = isItem(lines[i + 1])
        return (
          <p key={i} className={cn('mb-2', i > 0 && 'mt-5', isHeading && 'font-extrabold text-base')}>
            {line}
          </p>
        )
      })}
    </div>
  )
}

export function RulesPage() {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<RulesTexts | null>(null)

  const { data: me } = useQuery({ queryKey: ['me'], queryFn: usersApi.me, staleTime: 5 * 60_000 })
  const { texts, isError } = useRulesTexts()
  const rules = useRules()
  const isAdmin = me?.role === 'admin' || me?.role === 'superadmin'

  const { mutate: save, isPending, isError: isSaveError } = useMutation({
    mutationFn: rulesApi.save,
    onSuccess: (saved) => {
      queryClient.setQueryData(['rules'], saved)
      setDraft(null)
    },
  })

  if (!texts && !isError) return <PageSpinner />

  return (
    <div className="pb-6">
      <PageHeader title={tr('Правила')} backTo="" />

      <div className="px-4">
        {draft ? (
          <>
            {(['ru', 'en'] as const).map((lang) => (
              <label key={lang} className="block mb-4">
                <span className="ui-label block mb-1">{lang === 'ru' ? tr('На русском') : tr('На английском')}</span>
                <textarea
                  value={draft[lang]}
                  onChange={(e) => setDraft({ ...draft, [lang]: e.target.value })}
                  rows={12}
                  maxLength={RULES_MAX_LENGTH}
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50 transition-colors"
                />
              </label>
            ))}
            <p className="text-tg-muted text-xs mb-4 leading-snug">
              {tr('Строки, которые начинаются с «- », станут списком, а строка перед списком заголовком. Если один из текстов пустой, все увидят другой. Если пустые оба, ссылки на правила при записи не будет.')}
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
            {rules
              ? <RulesText text={rules} />
              : <p className="text-tg-muted text-sm">{isError ? tr('Не удалось загрузить правила.') : tr('Правил пока нет.')}</p>}
            {isAdmin && texts && (
              <button
                onClick={() => setDraft(texts)}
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
