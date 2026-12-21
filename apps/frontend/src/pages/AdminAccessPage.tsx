import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { adminApi, usersApi } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { PageSpinner } from '@/components/ui/Spinner'
import { tr } from '@/i18n'

type GrantRole = 'organizer' | 'admin'

export function AdminAccessPage() {
  const navigate = useNavigate()
  const [telegramId, setTelegramId] = useState('')
  const [role, setRole] = useState<GrantRole>('organizer')
  const [organizerApproved, setOrganizerApproved] = useState(true)
  const [result, setResult] = useState<string | null>(null)
  const [courtName, setCourtName] = useState('')
  const [courtMapsUrl, setCourtMapsUrl] = useState('')
  const [courtResult, setCourtResult] = useState<string | null>(null)

  const { data: me, isLoading } = useQuery({
    queryKey: ['me'],
    queryFn: usersApi.me,
    staleTime: 60_000,
  })

  const { mutate: grant, isPending } = useMutation({
    mutationFn: () => adminApi.grantAccess({
      telegram_id: Number(telegramId),
      role,
      organizer_approved: role === 'organizer' ? organizerApproved : true,
    }),
    onSuccess: (user) => {
      setResult(
        `${tr('Готово')}: tg ${user.telegram_id} → ${user.role}${user.role === 'organizer' ? (user.organizer_approved ? ' (approved)' : ' (pending)') : ''}`
      )
      setTelegramId('')
    },
    onError: () => {
      setResult(tr('Не удалось выдать права. Проверь Telegram ID и попробуй снова.'))
    },
  })
  const { mutate: createCourt, isPending: isCourtCreating } = useMutation({
    mutationFn: () => adminApi.createCourt({
      name: courtName.trim(),
      maps_url: courtMapsUrl.trim(),
    }),
    onSuccess: (court) => {
      setCourtResult(`${tr('Корт добавлен')}: ${court.name}`)
      setCourtName('')
      setCourtMapsUrl('')
    },
    onError: () => {
      setCourtResult(tr('Не удалось добавить корт. Проверь название и ссылку на карты.'))
    },
  })

  if (isLoading) return <PageSpinner />
  if (!me || (me.role !== 'admin' && me.role !== 'superadmin')) {
    return (
      <div className="p-4 text-tg-muted text-sm">
        {tr('Доступ запрещен')}
        <button onClick={() => navigate('/profile')} className="block mt-3 text-tg-accent text-sm font-bold">
          {tr('В профиль')}
        </button>
      </div>
    )
  }

  return (
    <div className="pb-6">
      <PageHeader title={tr('Админ: доступы')} backTo="/profile" />

      <div className="px-4">
        <div className="bg-tg-card rounded-tg p-4 mb-3">
          <p className="ui-label mb-2">Telegram ID</p>
          <input
            type="text"
            inputMode="numeric"
            value={telegramId}
            onChange={(e) => setTelegramId(e.target.value.replace(/[^\d]/g, ''))}
            placeholder={tr('например 123456789')}
            className="w-full bg-white/5 border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50"
          />
        </div>

        <div className="bg-tg-card rounded-tg p-4 mb-3">
          <p className="ui-label mb-2">{tr('Роль')}</p>
          <div className="flex gap-2 mb-3">
            {(['organizer', 'admin'] as GrantRole[]).map((r) => (
              <button
                key={r}
                onClick={() => setRole(r)}
                className={`text-xs font-bold px-3.5 py-1.5 rounded-full ${role === r ? 'bg-tg-accent text-tg-btn-text' : 'bg-white/5 text-tg-muted'}`}
              >
                {r === 'organizer' ? tr('Организатор') : tr('Админ')}
              </button>
            ))}
          </div>

          {role === 'organizer' && (
            <label className="flex items-center gap-2 text-sm text-tg-text">
              <input
                type="checkbox"
                checked={organizerApproved}
                onChange={(e) => setOrganizerApproved(e.target.checked)}
                className="accent-[#4de8b0]"
              />
              {tr('Аппрувнутый организатор')}
            </label>
          )}
        </div>

        <button
          onClick={() => grant()}
          disabled={telegramId.length < 5 || isPending}
          className="w-full bg-tg-accent text-tg-btn-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
        >
          {isPending ? tr('Сохраняем...') : tr('Выдать права')}
        </button>

        {result && (
          <div className="mt-3 text-xs text-tg-muted bg-tg-card rounded-tg-sm p-3">
            {result}
          </div>
        )}

        <button
          type="button"
          onClick={() => navigate('/admin/courts')}
          className="w-full text-left bg-tg-card rounded-tg p-4 mb-3 active:opacity-70"
        >
          <p className="ui-body-strong">{tr('Корты')}</p>
          <p className="text-tg-muted text-xs mt-0.5">{tr('Список, редактирование, удаление')}</p>
        </button>

        <div className="bg-tg-card rounded-tg p-4 mt-4">
          <p className="ui-body-strong mb-3">{tr('Добавить корт')}</p>

          <p className="ui-label mb-2">{tr('Название')}</p>
          <input
            type="text"
            value={courtName}
            onChange={(e) => setCourtName(e.target.value)}
            placeholder={tr('например Padel X')}
            className="w-full bg-white/5 border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 mb-3"
          />

          <p className="ui-label mb-2">{tr('Ссылка на карты')}</p>
          <input
            type="url"
            value={courtMapsUrl}
            onChange={(e) => setCourtMapsUrl(e.target.value)}
            placeholder="https://maps.google.com/..."
            className="w-full bg-white/5 border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50"
          />

          <button
            onClick={() => createCourt()}
            disabled={courtName.trim().length < 2 || courtMapsUrl.trim().length < 10 || isCourtCreating}
            className="w-full mt-3 bg-tg-accent text-tg-btn-text font-bold text-sm py-2.5 rounded-3xl active:opacity-70 disabled:opacity-60"
          >
            {isCourtCreating ? tr('Сохраняем...') : tr('Добавить корт')}
          </button>

          {courtResult && (
            <div className="mt-3 text-xs text-tg-muted bg-white/5 rounded-tg-sm p-3">
              {courtResult}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
