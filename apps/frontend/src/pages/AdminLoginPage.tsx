import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Lock, LogIn } from 'lucide-react'
import { usersApi } from '@/lib/api'
import { getTgUser } from '@/lib/telegram'
import { tr } from '@/i18n'

const ADMIN_TG_KEY = 'padelbook_admin_tg_id'

export function getAdminTgId(): string | null {
  return localStorage.getItem(ADMIN_TG_KEY)
}

export function setAdminTgId(id: string) {
  localStorage.setItem(ADMIN_TG_KEY, id)
}

export function clearAdminTgId() {
  localStorage.removeItem(ADMIN_TG_KEY)
}

export function AdminLoginPage() {
  const navigate = useNavigate()
  const tgUser = getTgUser()
  const [telegramId, setTelegramId] = useState(tgUser?.id?.toString() ?? '')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const handleLogin = async () => {
    setError('')
    const id = telegramId.trim()
    if (!id || !/^\d+$/.test(id)) {
      setError(tr('Введите корректный Telegram ID'))
      return
    }

    setLoading(true)
    try {
      const user = await usersApi.me()
      if (user.role !== 'admin' && user.role !== 'superadmin') {
        setError(tr('У вас нет прав администратора'))
        setLoading(false)
        return
      }
      setAdminTgId(id)
      navigate('/admin/dashboard', { replace: true })
    } catch {
      setError(tr('Не удалось проверить доступ. Попробуйте снова.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-[80vh] flex items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="flex flex-col items-center mb-8">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-tg-accent to-tg-accent2 flex items-center justify-center mb-4 shadow-lg shadow-tg-accent/20">
            <Lock className="w-8 h-8 text-white" strokeWidth={2} />
          </div>
          <h1 className="text-tg-text text-2xl font-extrabold">Admin Panel</h1>
          <p className="text-tg-muted text-sm mt-1">PadelBook Dashboard</p>
        </div>

        <div className="bg-tg-card border border-tg-border rounded-tg p-5">
          <label className="block text-tg-muted text-xs font-semibold uppercase tracking-wider mb-2">
            Telegram User ID
          </label>
          <input
            type="text"
            inputMode="numeric"
            value={telegramId}
            onChange={(e) => setTelegramId(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleLogin()}
            placeholder="123456789"
            className="w-full bg-tg-secondary border border-tg-border rounded-tg-sm px-4 py-3 text-tg-text text-base placeholder:text-tg-muted/50 outline-none focus:border-tg-accent/50 transition-colors mb-4"
          />

          {error && (
            <div className="bg-red-500/10 border border-red-500/20 rounded-tg-sm px-3 py-2.5 mb-4">
              <p className="text-red-400 text-sm font-medium">{error}</p>
            </div>
          )}

          <button
            onClick={handleLogin}
            disabled={loading || !telegramId.trim()}
            className="w-full flex items-center justify-center gap-2 bg-gradient-to-r from-tg-accent to-tg-accent2 text-white font-bold text-base py-3.5 rounded-tg-sm active:opacity-80 disabled:opacity-40 transition-opacity"
          >
            {loading ? (
              <div className="w-5 h-5 rounded-full border-2 border-white/30 border-t-white animate-spin" />
            ) : (
              <>
                <LogIn className="w-5 h-5" strokeWidth={2} />
                {tr('Войти')}
              </>
            )}
          </button>
        </div>

        <p className="text-center text-tg-muted/40 text-xs mt-6">
          {tr('Доступ только для администраторов')}
        </p>
      </div>
    </div>
  )
}
