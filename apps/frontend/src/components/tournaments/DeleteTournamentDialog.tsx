import { useMutation, useQueryClient } from '@tanstack/react-query'
import { createPortal } from 'react-dom'

import { tr } from '@/i18n'
import { tournamentsApi, type Tournament } from '@/lib/api'

interface Props {
  tournament: Tournament
  onClose: () => void
  onDeleted?: () => void
}

/** Asks before deleting a tournament and says what will happen to its players. */
export function DeleteTournamentDialog({ tournament, onClose, onDeleted }: Props) {
  const queryClient = useQueryClient()
  const { mutate: remove, isPending, error } = useMutation({
    mutationFn: () => tournamentsApi.delete(tournament.id),
    onSuccess: () => {
      onClose()
      onDeleted?.()
      // Ratings may have changed too, so refresh everything on screen.
      void queryClient.invalidateQueries({
        predicate: (q) => !(q.queryKey[0] === 'tournament' && String(q.queryKey[1]) === String(tournament.id)),
      })
    },
  })
  const { status } = tournament
  const reason = (error as { response?: { status?: number; data?: { detail?: string } } } | null)?.response
  const close = () => !isPending && onClose()

  return createPortal(
    <div className="fixed inset-0 z-[220] flex items-end sm:items-center justify-center p-4">
      <button aria-label={tr('Закрыть')} className="absolute inset-0 bg-black/60" onClick={close} />
      <div role="dialog" aria-modal="true" className="relative w-full max-w-md bg-tg-card border border-tg-border rounded-tg p-4">
        <p className="text-tg-text text-base font-bold mb-3">{tr('Удалить турнир?')}</p>
        <div className="text-tg-muted text-sm mb-4 space-y-2">
          <p>{tr('«{title}» исчезнет у всех, вернуть его будет нельзя.', { title: tournament.title })}</p>
          {(status === 'registration' || status === 'active') && (
            <p>{tr('Участники получат сообщение об отмене. Оплата картой вернётся им на баланс.')}</p>
          )}
          {(status === 'active' || status === 'completed') && (
            <p>{tr('Сыгранные матчи перестанут учитываться в рейтинге игроков.')}</p>
          )}
        </div>
        {error && (
          <p role="alert" className="text-red-400 text-sm mb-3">
            {(reason?.status === 409 && reason.data?.detail) || tr('Не удалось удалить турнир. Попробуйте ещё раз.')}
          </p>
        )}
        <div className="flex flex-col gap-2">
          <button
            onClick={() => remove()}
            disabled={isPending}
            className="w-full py-3 rounded-tg-sm bg-red-600 text-white font-bold text-base active:opacity-80 disabled:opacity-50"
          >
            {isPending ? tr('Удаление...') : tr('Удалить турнир')}
          </button>
          <button
            onClick={close}
            className="w-full py-2.5 rounded-tg-sm border border-tg-border text-tg-muted font-medium active:opacity-70"
          >
            {tr('Отмена')}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  )
}
