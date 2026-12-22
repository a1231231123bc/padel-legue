import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, MapPin, Pencil, RefreshCw, Trash2 } from 'lucide-react'
import { adminApi, type Court } from '@/lib/api'
import { PageSpinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/utils'
import { tr } from '@/i18n'

const COURT_TYPE_LABELS: Record<string, string> = {
  indoor: 'Крытый',
  outdoor: 'Открытый',
}

export function AdminCourtsPage() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [editingCourt, setEditingCourt] = useState<Court | null>(null)
  const [deleteConfirmId, setDeleteConfirmId] = useState<number | null>(null)
  const [editName, setEditName] = useState('')
  const [editMapsUrl, setEditMapsUrl] = useState('')
  const [editIsActive, setEditIsActive] = useState(true)

  const { data: courts, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['admin-courts'],
    queryFn: () => adminApi.listCourts(),
    staleTime: 30_000,
  })

  const { mutate: updateCourt, isPending: isUpdating } = useMutation({
    mutationFn: (id: number) =>
      adminApi.updateCourt(id, {
        name: editName.trim(),
        maps_url: editMapsUrl.trim() || undefined,
        is_active: editIsActive,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-courts'] })
      queryClient.invalidateQueries({ queryKey: ['courts'] })
      setEditingCourt(null)
    },
  })

  const [deleteError, setDeleteError] = useState<string | null>(null)
  const { mutate: deleteCourt, isPending: isDeleting } = useMutation({
    mutationFn: (id: number) => adminApi.deleteCourt(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin-courts'] })
      queryClient.invalidateQueries({ queryKey: ['courts'] })
      setDeleteConfirmId(null)
      setDeleteError(null)
    },
    onError: (err) => {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      setDeleteError(msg || tr('Не удалось удалить'))
    },
  })

  const openEdit = (court: Court) => {
    setEditingCourt(court)
    setEditName(court.name)
    setEditMapsUrl(court.maps_url || '')
    setEditIsActive(court.is_active)
  }

  if (isLoading) return <PageSpinner />
  if (error || !courts) {
    const axErr = error as { response?: { data?: { detail?: string } }; message?: string } | null
    const detail = axErr?.response?.data?.detail ?? axErr?.message ?? ''
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center px-4 gap-4">
        <p className="text-red-400 font-semibold">{tr('Ошибка загрузки')}</p>
        {detail && <p className="text-tg-muted text-xs text-center max-w-xs break-all">{detail}</p>}
        <button onClick={() => refetch()} className="text-tg-accent font-bold text-sm">{tr('Попробовать снова')}</button>
        <button onClick={() => navigate(-1)} className="text-tg-muted text-sm">{tr('Назад')}</button>
      </div>
    )
  }

  return (
    <div className="pb-8">
      <div className="px-4 pt-4 pb-3 flex items-center gap-3">
        <button
          onClick={() => navigate('/admin/access')}
          className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70"
        >
          <ArrowLeft className="w-4 h-4" strokeWidth={2} />
        </button>
        <div className="flex-1 min-w-0">
          <h1 className="text-tg-text text-lg font-extrabold">{tr('Корты')}</h1>
          <p className="text-tg-muted text-xs">{tr('{n} кортов', { n: courts.length })}</p>
        </div>
        <button
          onClick={() => refetch()}
          className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70"
        >
          <RefreshCw className={cn('w-4 h-4', isFetching && 'animate-spin')} strokeWidth={2} />
        </button>
      </div>

      <div className="px-4 space-y-3">
        {courts.map((court) => (
          <div
            key={court.id}
            className={cn(
              'flex items-center justify-between gap-3 p-4 rounded-tg border',
              court.is_active ? 'bg-tg-card border-tg-border' : 'bg-tg-card/50 border-tg-border/50 opacity-75',
            )}
          >
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <p className="text-tg-text font-extrabold text-base truncate">{court.name}</p>
                {!court.is_active && (
                  <span className="text-tg-muted text-xs font-medium shrink-0">{tr('(скрыт)')}</span>
                )}
              </div>
              <p className="text-tg-muted text-xs mt-0.5">
                {tr(COURT_TYPE_LABELS[court.court_type] ?? court.court_type)} · {court.price_per_hour} {court.currency}/{tr('ч')}
              </p>
              {court.maps_url && (
                <a
                  href={court.maps_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-tg-accent text-xs mt-1 active:opacity-70"
                >
                  <MapPin className="w-3 h-3" strokeWidth={2} />
                  {tr('Карты')}
                </a>
              )}
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => openEdit(court)}
                className="w-9 h-9 rounded-full bg-tg-secondary border border-tg-border flex items-center justify-center text-tg-text active:opacity-70"
                aria-label={tr('Редактировать')}
              >
                <Pencil className="w-4 h-4" strokeWidth={2} />
              </button>
              <button
                onClick={() => setDeleteConfirmId(court.id)}
                className="w-9 h-9 rounded-full bg-red-500/20 border border-red-500/50 flex items-center justify-center text-red-400 active:opacity-70"
                aria-label={tr('Удалить')}
              >
                <Trash2 className="w-4 h-4" strokeWidth={2} />
              </button>
            </div>
          </div>
        ))}

        {courts.length === 0 && (
          <p className="text-tg-muted text-sm text-center py-8">{tr('Нет кортов. Добавьте корт в разделе «Управление».')}</p>
        )}
      </div>

      {/* Edit modal */}
      {editingCourt && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50"
          onClick={() => setEditingCourt(null)}
        >
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8 mb-20"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
            <h3 className="text-tg-text font-extrabold text-lg mb-4">{tr('Редактировать корт')}</h3>

            <div className="space-y-4 mb-6">
              <div>
                <label className="text-tg-muted text-xs font-medium block mb-1.5">{tr('Название')}</label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  placeholder="Padel Club JBR"
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50"
                />
              </div>
              <div>
                <label className="text-tg-muted text-xs font-medium block mb-1.5">{tr('Ссылка на карты')}</label>
                <input
                  type="url"
                  value={editMapsUrl}
                  onChange={(e) => setEditMapsUrl(e.target.value)}
                  placeholder="https://maps.google.com/..."
                  className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm outline-none focus:border-tg-accent/50"
                />
              </div>
              <label className="flex items-center gap-2 text-tg-text text-sm cursor-pointer">
                <input
                  type="checkbox"
                  checked={editIsActive}
                  onChange={(e) => setEditIsActive(e.target.checked)}
                  className="accent-[#4de8b0]"
                />
                {tr('Активен (отображается в списке)')}
              </label>
            </div>

            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => setEditingCourt(null)}
                className="flex-1 bg-tg-card text-tg-text font-bold text-sm py-3 rounded-tg border border-tg-border active:opacity-70"
              >
                {tr('Отмена')}
              </button>
              <button
                type="button"
                onClick={() => updateCourt(editingCourt.id)}
                disabled={editName.trim().length < 2 || isUpdating}
                className="flex-1 bg-tg-accent text-tg-btn-text font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isUpdating ? tr('Сохранение...') : tr('Сохранить')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Delete confirm */}
      {deleteConfirmId && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50"
          onClick={() => { setDeleteConfirmId(null); setDeleteError(null) }}
        >
          <div
            className="payment-modal-panel w-full max-w-md bg-tg-bg rounded-t-[20px] px-5 pt-6 pb-8 mb-20"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="w-10 h-1 bg-tg-border rounded-full mx-auto mb-5" />
            <h3 className="text-tg-text font-extrabold text-lg mb-2">{tr('Удалить корт?')}</h3>
            <p className="text-tg-muted text-sm mb-2">
              {tr('Невозможно удалить корт, если есть бронирования. Отмените их сначала.')}
            </p>
            {deleteError && <p className="text-red-400 text-sm mb-4">{deleteError}</p>}
            <div className="flex gap-3 mt-6">
              <button
                type="button"
                onClick={() => setDeleteConfirmId(null)}
                className="flex-1 bg-tg-card text-tg-text font-bold text-sm py-3 rounded-tg border border-tg-border active:opacity-70"
              >
                {tr('Отмена')}
              </button>
              <button
                type="button"
                onClick={() => deleteCourt(deleteConfirmId)}
                disabled={isDeleting}
                className="flex-1 bg-red-500 text-white font-bold text-sm py-3 rounded-tg active:opacity-70 disabled:opacity-50"
              >
                {isDeleting ? tr('Удаление...') : tr('Удалить')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
