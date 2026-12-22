import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Trophy, Calendar, CreditCard, Wallet,
  RefreshCw, Star, Gamepad2, Award, UserCircle,
  Shield, TrendingUp, ChevronRight,
} from 'lucide-react'
import { adminApi, type AdminUserDashboard } from '@/lib/api'
import { PageSpinner } from '@/components/ui/Spinner'
import { isBloom } from '@/lib/theme'
import { GenderPicker } from '@/components/bloom/MixedRegistration'
import { tr, locale } from '@/i18n'

const STATUS_COLORS: Record<string, string> = {
  completed: '#14b875', active: '#0e98ba', registration: '#f59e0b',
  draft: '#6b7280', cancelled: '#ef4444', pending: '#f59e0b',
  confirmed: '#14b875', failed: '#ef4444', refunded: '#8b5cf6', created: '#6b7280',
}

const ROLE_LABELS: Record<string, { label: string; color: string }> = {
  user: { label: 'Игрок', color: '#6b7280' },
  organizer: { label: 'Организатор', color: '#0e98ba' },
  admin: { label: 'Админ', color: '#f59e0b' },
  superadmin: { label: 'Суперадмин', color: '#ef4444' },
}

function formatFils(fils: number, currency = 'AED'): string {
  return `${(fils / 100).toFixed(2)} ${currency}`
}

export function AdminUserDashboardPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const userId = Number(id)

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['admin-user-dashboard', userId],
    queryFn: () => adminApi.userDashboard(userId),
    staleTime: 15_000,
    enabled: !!userId,
  })

  if (isLoading) return <PageSpinner />
  if (error || !data) {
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

  const { user: u, summary: s } = data

  return (
    <div className="pb-8">
      {/* Header */}
      <div className="px-4 pt-4 pb-3 flex items-center gap-3">
        <button onClick={() => navigate(-1)} className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70">
          <ArrowLeft className="w-4 h-4" strokeWidth={2} />
        </button>
        <div className="flex-1 min-w-0">
          <h1 className="text-tg-text text-lg font-extrabold truncate">{u.name}</h1>
          <p className="text-tg-muted text-xs">{u.username ? `@${u.username}` : `ID ${u.telegram_id}`}</p>
        </div>
        <button onClick={() => refetch()} className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70">
          <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} strokeWidth={2} />
        </button>
      </div>

      <div className="px-4 space-y-4">
        <UserProfileCard user={u} />
        <StatsGrid summary={s} />
        <FinancialCard summary={s} wallet={data.wallet} />
        {data.tournaments.length > 0 && <TournamentsList tournaments={data.tournaments} navigate={navigate} />}
        {data.organized.length > 0 && <OrganizedList organized={data.organized} navigate={navigate} />}
        {data.payments.length > 0 && <PaymentsList payments={data.payments} />}
        {data.wallet_transactions.length > 0 && <WalletTransactions transactions={data.wallet_transactions} />}
      </div>
    </div>
  )
}

function UserProfileCard({ user: u }: { user: AdminUserDashboard['user'] }) {
  const role = ROLE_LABELS[u.role] ?? ROLE_LABELS.user
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-4">
        {u.photo_url ? (
          <img src={u.photo_url} alt="" className="w-14 h-14 rounded-full object-cover" />
        ) : (
          <div className="w-14 h-14 rounded-full bg-gradient-to-br from-tg-accent to-tg-accent2 flex items-center justify-center">
            <UserCircle className="w-7 h-7 text-white" strokeWidth={1.5} />
          </div>
        )}
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <p className="text-tg-text text-base font-extrabold truncate">{u.name}</p>
            <span className="text-[9px] font-bold px-2 py-0.5 rounded-full" style={{ backgroundColor: `${role.color}20`, color: role.color }}>
              {tr(role.label)}
            </span>
          </div>
          <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-tg-muted">
            {u.username && <span>@{u.username}</span>}
            <span>TG: {u.telegram_id}</span>
            <span>{tr('С')} {u.created_at ? new Date(u.created_at).toLocaleDateString(locale()) : '—'}</span>
          </div>
        </div>
      </div>
      {isBloom && <AdminGenderRow userId={u.id} gender={u.gender ?? null} />}
      {/* Level & rating bar */}
      <div className="mt-3 pt-3 border-t border-tg-border flex items-center gap-4">
        <div className="flex items-center gap-1.5">
          <Trophy className="w-3.5 h-3.5 text-tg-accent" strokeWidth={2} />
          <span className="text-tg-text text-sm font-extrabold">{u.level}</span>
          <span className="text-tg-muted text-[10px]">{tr('уровень')}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <Star className="w-3.5 h-3.5 text-yellow-500" strokeWidth={2} />
          <span className="text-tg-text text-sm font-extrabold">{u.rating}</span>
          <span className="text-tg-muted text-[10px]">{tr('рейтинг')}</span>
        </div>
        {u.winrate > 0 && (
          <div className="flex items-center gap-1.5">
            <TrendingUp className="w-3.5 h-3.5 text-green-400" strokeWidth={2} />
            <span className="text-tg-text text-sm font-extrabold">{u.winrate}%</span>
            <span className="text-tg-muted text-[10px]">{tr('побед')}</span>
          </div>
        )}
      </div>
    </div>
  )
}

function StatsGrid({ summary: s }: { summary: AdminUserDashboard['summary'] }) {
  const stats = [
    { icon: Gamepad2, label: tr('Турниры'), value: s.tournaments_played, color: '#14b875' },
    { icon: Award, label: tr('Организовал'), value: s.tournaments_organized, color: '#0e98ba' },
    { icon: Calendar, label: tr('Бронирования'), value: s.bookings_count, color: '#f59e0b' },
    { icon: CreditCard, label: tr('Платежи'), value: s.payments_count, color: '#8b5cf6' },
  ]
  return (
    <div className="grid grid-cols-4 gap-2">
      {stats.map((k) => (
        <div key={k.label} className="bg-tg-card border border-tg-border rounded-tg p-3 text-center">
          <k.icon className="w-4 h-4 mx-auto mb-1" style={{ color: k.color }} strokeWidth={2} />
          <p className="text-tg-text text-lg font-extrabold leading-none">{k.value}</p>
          <p className="text-tg-muted text-[8px] font-semibold uppercase mt-0.5">{k.label}</p>
        </div>
      ))}
    </div>
  )
}

function FinancialCard({ summary: s, wallet }: { summary: AdminUserDashboard['summary']; wallet: AdminUserDashboard['wallet'] }) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-3">
        <CreditCard className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <span className="text-tg-text text-sm font-bold">{tr('Финансы')}</span>
      </div>
      <div className="grid grid-cols-3 gap-3">
        <div>
          <p className="text-tg-muted text-[10px] font-semibold uppercase">{tr('Потрачено')}</p>
          <p className="text-tg-text text-sm font-extrabold">{formatFils(s.total_spent)}</p>
        </div>
        <div>
          <p className="text-tg-muted text-[10px] font-semibold uppercase">{tr('Возвраты')}</p>
          <p className="text-purple-400 text-sm font-extrabold">{formatFils(s.total_refunded)}</p>
        </div>
        <div>
          <p className="text-tg-muted text-[10px] font-semibold uppercase">{tr('Баланс')}</p>
          <p className="text-tg-accent text-sm font-extrabold">
            {wallet ? formatFils(wallet.balance, wallet.currency) : '0.00 AED'}
          </p>
        </div>
      </div>
    </div>
  )
}

function TournamentsList({ tournaments, navigate }: {
  tournaments: AdminUserDashboard['tournaments']
  navigate: (path: string) => void
}) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg overflow-hidden">
      <div className="px-4 py-3 border-b border-tg-border flex items-center gap-2">
        <Trophy className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <span className="text-tg-text text-sm font-bold">{tr('Турниры')} ({tournaments.length})</span>
      </div>
      <div className="divide-y divide-tg-border">
        {tournaments.map((t) => (
          <button key={t.id} onClick={() => navigate(`/admin/tournaments/${t.id}`)} className="w-full px-4 py-2.5 flex items-center gap-3 text-left active:opacity-70">
            <div className="flex-1 min-w-0">
              <p className="text-tg-text text-sm font-bold truncate">{t.title}</p>
              <p className="text-tg-muted text-[10px]">{t.date} · {t.format}</p>
            </div>
            <span
              className="text-[9px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap"
              style={{ backgroundColor: `${STATUS_COLORS[t.status] ?? '#6b7280'}20`, color: STATUS_COLORS[t.status] ?? '#6b7280' }}
            >
              {t.status}
            </span>
            <ChevronRight className="w-4 h-4 text-tg-muted flex-shrink-0" strokeWidth={2} />
          </button>
        ))}
      </div>
    </div>
  )
}

function OrganizedList({ organized, navigate }: {
  organized: AdminUserDashboard['organized']
  navigate: (path: string) => void
}) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg overflow-hidden">
      <div className="px-4 py-3 border-b border-tg-border flex items-center gap-2">
        <Shield className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <span className="text-tg-text text-sm font-bold">{tr('Организованные')} ({organized.length})</span>
      </div>
      <div className="divide-y divide-tg-border">
        {organized.map((t) => (
          <button key={t.id} onClick={() => navigate(`/admin/tournaments/${t.id}`)} className="w-full px-4 py-2.5 flex items-center gap-3 text-left active:opacity-70">
            <div className="flex-1 min-w-0">
              <p className="text-tg-text text-sm font-bold truncate">{t.title}</p>
              <p className="text-tg-muted text-[10px]">{t.date} · {t.format} · {tr('макс')} {t.max_participants}</p>
            </div>
            <span
              className="text-[9px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap"
              style={{ backgroundColor: `${STATUS_COLORS[t.status] ?? '#6b7280'}20`, color: STATUS_COLORS[t.status] ?? '#6b7280' }}
            >
              {t.status}
            </span>
            <ChevronRight className="w-4 h-4 text-tg-muted flex-shrink-0" strokeWidth={2} />
          </button>
        ))}
      </div>
    </div>
  )
}

function PaymentsList({ payments }: { payments: AdminUserDashboard['payments'] }) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg overflow-hidden">
      <div className="px-4 py-3 border-b border-tg-border flex items-center gap-2">
        <CreditCard className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <span className="text-tg-text text-sm font-bold">{tr('Платежи')} ({payments.length})</span>
      </div>
      <div className="divide-y divide-tg-border">
        {payments.map((p) => (
          <div key={p.id} className="px-4 py-2.5 flex items-center gap-3">
            <div className="flex-1 min-w-0">
              <p className="text-tg-text text-sm font-bold">
                #{p.id} {p.tournament_id ? `· ${tr('Турнир')} #${p.tournament_id}` : ''}{p.booking_id ? `· ${tr('Букинг')} #${p.booking_id}` : ''}
              </p>
              <p className="text-tg-muted text-[10px]">
                {p.created_at ? new Date(p.created_at).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'}
              </p>
            </div>
            <div className="text-right flex-shrink-0">
              <p className="text-tg-text text-sm font-extrabold">{formatFils(p.amount, p.currency)}</p>
              <span
                className="text-[9px] font-bold px-1.5 py-0.5 rounded-full"
                style={{ backgroundColor: `${STATUS_COLORS[p.status] ?? '#6b7280'}20`, color: STATUS_COLORS[p.status] ?? '#6b7280' }}
              >
                {p.status}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function WalletTransactions({ transactions }: { transactions: AdminUserDashboard['wallet_transactions'] }) {
  const TYPE_LABELS: Record<string, { label: string; sign: string; color: string }> = {
    cancellation_credit: { label: tr('Возврат (отмена)'), sign: '+', color: '#14b875' },
    booking_debit: { label: tr('Букинг'), sign: '−', color: '#ef4444' },
    tournament_debit: { label: tr('Турнир'), sign: '−', color: '#ef4444' },
    tournament_refund_credit: { label: tr('Возврат (турнир)'), sign: '+', color: '#14b875' },
    manual_credit: { label: tr('Начисление'), sign: '+', color: '#14b875' },
    manual_debit: { label: tr('Списание'), sign: '−', color: '#ef4444' },
  }

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg overflow-hidden">
      <div className="px-4 py-3 border-b border-tg-border flex items-center gap-2">
        <Wallet className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <span className="text-tg-text text-sm font-bold">{tr('Кошелёк')} ({transactions.length})</span>
      </div>
      <div className="divide-y divide-tg-border">
        {transactions.map((tx, i) => {
          const info = TYPE_LABELS[tx.type] ?? { label: tx.type, sign: '', color: '#6b7280' }
          return (
            <div key={i} className="px-4 py-2.5 flex items-center gap-3">
              <div className="flex-1 min-w-0">
                <p className="text-tg-text text-sm font-bold">{tr(info.label)}</p>
                <p className="text-tg-muted text-[10px]">
                  {tx.reference_type && tx.reference_id ? `${tx.reference_type} #${tx.reference_id} · ` : ''}
                  {tx.created_at ? new Date(tx.created_at).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : ''}
                </p>
              </div>
              <div className="text-right flex-shrink-0">
                <p className="text-sm font-extrabold" style={{ color: info.color }}>
                  {info.sign}{(tx.amount / 100).toFixed(2)} AED
                </p>
                <p className="text-tg-muted text-[9px]">→ {(tx.balance_after / 100).toFixed(2)}</p>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

/** Bloom: players set gender once; an admin can correct a wrong choice here. */
function AdminGenderRow({ userId, gender }: { userId: number; gender: 'female' | 'male' | null }) {
  const queryClient = useQueryClient()
  const { mutate, isPending, error } = useMutation({
    mutationFn: (g: 'female' | 'male' | null) => adminApi.setUserGender(userId, g),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin-user-dashboard', userId] }),
  })
  return (
    <div className="mt-3 pt-3 border-t border-tg-border">
      <div className="flex items-center justify-between mb-2">
        <span className="text-tg-muted text-xs font-semibold">{tr('Пол')} {gender ? '' : tr('· не указан')}</span>
        {gender && (
          <button onClick={() => mutate(null)} disabled={isPending} className="text-tg-muted text-xs active:opacity-70">
            {tr('Сбросить')}
          </button>
        )}
      </div>
      <GenderPicker value={gender} onChange={(g) => mutate(g)} disabled={isPending} />
      {error && <p className="text-red-400 text-xs mt-2">{tr('Не удалось сохранить')}</p>}
    </div>
  )
}
