/**
 * Floating "..." actions menu on the Tournament Detail page.
 * Extracted from the monolithic page in 2026-05; behaviour preserved.
 */
import { Ban, Copy, LogOut, Pencil, Trash2 } from 'lucide-react'
import { tr } from '@/i18n'

interface Props {
  open: boolean
  onClose: () => void
  entryCode: string
  onCopyCode: () => void
  /** Show "Leave tournament" button. */
  canLeave: boolean
  isLeaving: boolean
  hasTournamentPrice: boolean
  onLeave: () => void
  canEdit: boolean
  onEdit: () => void
  canCancel: boolean
  isCancelling: boolean
  onCancel: () => void
  canDelete: boolean
  isDeleting: boolean
  onDelete: () => void
}

export function TournamentActionsMenu({
  open,
  onClose,
  entryCode,
  onCopyCode,
  canLeave,
  isLeaving,
  hasTournamentPrice,
  onLeave,
  canEdit,
  onEdit,
  canCancel,
  isCancelling,
  onCancel,
  canDelete,
  isDeleting,
  onDelete,
}: Props) {
  if (!open) return null

  return (
    <>
      <button
        aria-label={tr('Закрыть меню действий')}
        className="fixed inset-0 z-20"
        onClick={onClose}
      />
      <div className="absolute right-4 top-12 z-30 w-56 bg-tg-card border border-tg-border rounded-tg-sm p-1.5">
        <button
          onClick={() => {
            onClose()
            onCopyCode()
          }}
          className="w-full rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70 inline-flex items-center justify-between"
        >
          <span>{tr('Код')}: {entryCode}</span>
          <Copy className="h-3.5 w-3.5 text-tg-muted" strokeWidth={2} />
        </button>

        {canLeave && (
          <button
            onClick={() => {
              onClose()
              const confirmMsg = hasTournamentPrice
                ? tr('Выйти из турнира?\nОплата будет зачислена на ваш баланс в приложении.')
                : tr('Точно выйти из турнира?')
              if (window.confirm(confirmMsg)) onLeave()
            }}
            disabled={isLeaving}
            className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-red-400 hover:bg-red-500/10 active:opacity-70 inline-flex items-center gap-2 disabled:opacity-60"
          >
            <LogOut className="h-3.5 w-3.5" strokeWidth={2} />
            {isLeaving ? tr('Выход...') : tr('Выйти из турнира')}
          </button>
        )}

        {canEdit && (
          <button
            onClick={() => {
              onClose()
              onEdit()
            }}
            className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-tg-text hover:bg-white/5 active:opacity-70 inline-flex items-center gap-2"
          >
            <Pencil className="h-3.5 w-3.5 text-tg-muted" strokeWidth={2} />
            {tr('Редактировать')}
          </button>
        )}

        {canCancel && (
          <button
            onClick={() => {
              onClose()
              onCancel()
            }}
            disabled={isCancelling}
            className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-red-400 hover:bg-red-500/10 active:opacity-70 inline-flex items-center gap-2 disabled:opacity-60"
          >
            <Ban className="h-3.5 w-3.5" strokeWidth={2} />
            {isCancelling ? tr('Отмена...') : tr('Отменить турнир')}
          </button>
        )}

        {canDelete && (
          <button
            onClick={() => {
              onClose()
              onDelete()
            }}
            disabled={isDeleting}
            className="w-full mt-1 rounded-lg px-3 py-2 text-left text-sm text-red-400 hover:bg-red-500/10 active:opacity-70 inline-flex items-center gap-2 disabled:opacity-60"
          >
            <Trash2 className="h-3.5 w-3.5" strokeWidth={2} />
            {isDeleting ? tr('Удаление...') : tr('Удалить турнир')}
          </button>
        )}
      </div>
    </>
  )
}
