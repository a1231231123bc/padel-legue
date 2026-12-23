import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  Users, Trophy, Calendar, CreditCard, TrendingUp,
  Wallet, Bell, LayoutGrid, LogOut, RefreshCw,
  Award, Zap, DollarSign, BarChart3,
} from 'lucide-react'
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, BarChart, Bar,
} from 'recharts'
import { adminApi, type AdminDashboardData } from '@/lib/api'
import { PageSpinner } from '@/components/ui/Spinner'
import { BLOOM_HEX, BRAND_NAME, isBloom } from '@/lib/theme'
import { tr, locale } from '@/i18n'

// Success / positive colour: PadelBook green, Bloom accent.
const OK_COLOR = isBloom ? BLOOM_HEX.accent : '#14b875'

const ACCENT_COLORS = [
  OK_COLOR, '#0e98ba', '#f59e0b', '#ef4444', '#8b5cf6',
  '#ec4899', '#06b6d4', '#84cc16',
]

const STATUS_COLORS: Record<string, string> = {
  completed: OK_COLOR,
  active: '#0e98ba',
  registration: '#f59e0b',
  draft: '#6b7280',
  cancelled: '#ef4444',
  pending: '#f59e0b',
  confirmed: OK_COLOR,
  failed: '#ef4444',
  refunded: '#8b5cf6',
  created: '#6b7280',
}

function formatAmount(fils: number, currency = 'AED'): string {
  return `${(fils / 100).toFixed(2)} ${currency}`
}

export function AdminDashboardPage() {
  const navigate = useNavigate()

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['admin-dashboard'],
    queryFn: adminApi.dashboard,
    staleTime: 30_000,
    refetchInterval: 60_000,
  })

  if (isLoading) return <PageSpinner />
  if (error || !data) {
    const axErr = error as { response?: { status?: number; data?: { detail?: string } }; message?: string } | null
    const status = axErr?.response?.status
    const detail = axErr?.response?.data?.detail ?? axErr?.message ?? ''
    const errMsg = status === 403
      ? tr('Нет доступа (требуется роль admin)')
      : tr('Ошибка загрузки данных')
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center px-4 gap-4">
        <p className="text-red-400 font-semibold">{errMsg}</p>
        {detail && <p className="text-tg-muted text-xs text-center max-w-xs break-all">{status}: {detail}</p>}
        <button onClick={() => refetch()} className="text-tg-accent font-bold text-sm">
          {tr('Попробовать снова')}
        </button>
        <button onClick={() => navigate(-1)} className="text-tg-muted text-sm">
          {tr('Назад')}
        </button>
      </div>
    )
  }

  return (
    <div className="pb-8">
      <Header onLogout={() => navigate('/profile')} onRefresh={() => refetch()} isFetching={isFetching} />
      <div className="px-4 space-y-5">
        <KpiCards data={data} />
        <UserGrowthChart data={data.users.growth} />
        <TournamentGrowthChart data={data.tournaments.growth} />
        <div className="grid grid-cols-2 gap-3">
          <TournamentsByStatusPie data={data.tournaments.by_status} />
          <TournamentsByFormatPie data={data.tournaments.by_format} />
        </div>
        <LevelDistribution data={data.users.levels} />
        <PaymentsOverview data={data.payments} />
        <TopPlayersTable players={data.users.top_players} />
        <RecentTournaments tournaments={data.tournaments.recent} />
        <RecentPayments payments={data.payments.recent} />
      </div>
    </div>
  )
}

function Header({ onLogout, onRefresh, isFetching }: { onLogout: () => void; onRefresh: () => void; isFetching: boolean }) {
  return (
    <div className="px-4 pt-5 pb-4 flex items-center justify-between">
      <div>
        <h1 className="text-tg-text text-xl font-extrabold">Dashboard</h1>
        <p className="text-tg-muted text-xs font-medium">{BRAND_NAME} Analytics</p>
      </div>
      <div className="flex items-center gap-2">
        <button
          onClick={onRefresh}
          className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70"
        >
          <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} strokeWidth={2} />
        </button>
        <button
          onClick={onLogout}
          className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-red-400 active:opacity-70"
        >
          <LogOut className="w-4 h-4" strokeWidth={2} />
        </button>
      </div>
    </div>
  )
}

function KpiCards({ data }: { data: AdminDashboardData }) {
  const kpis = [
    { icon: Users, label: tr('Пользователи'), value: data.users.total, sub: `+${data.users.new_week} ${tr('за неделю')}`, color: OK_COLOR },
    { icon: Trophy, label: tr('Турниры'), value: data.tournaments.total, sub: `${data.tournaments.by_status.active ?? 0} ${tr('активных')}`, color: '#0e98ba' },
    { icon: CreditCard, label: tr('Платежи'), value: data.payments.total, sub: `GMV ${formatAmount(data.payments.gmv)}`, color: '#f59e0b' },
    { icon: Wallet, label: tr('Кошельки'), value: data.payments.wallets_total, sub: `${tr('Баланс')} ${formatAmount(data.payments.wallets_balance_sum)}`, color: '#8b5cf6' },
    { icon: Calendar, label: tr('Бронирования'), value: data.bookings.total, sub: `${data.bookings.by_status.confirmed ?? 0} ${tr('подтв.')}`, color: '#ec4899' },
    { icon: Bell, label: tr('Уведомления'), value: data.notifications.total, sub: `${data.notifications.unread} ${tr('непрочит.')}`, color: '#06b6d4' },
  ]

  return (
    <div className="grid grid-cols-2 gap-3">
      {kpis.map((k) => (
        <div key={k.label} className="bg-tg-card border border-tg-border rounded-tg p-4 relative overflow-hidden">
          <div className="absolute top-3 right-3 w-8 h-8 rounded-lg flex items-center justify-center" style={{ backgroundColor: `${k.color}15` }}>
            <k.icon className="w-4 h-4" style={{ color: k.color }} strokeWidth={2} />
          </div>
          <p className="text-tg-muted text-[11px] font-semibold uppercase tracking-wider mb-1">{k.label}</p>
          <p className="text-tg-text text-2xl font-extrabold leading-none mb-1">{k.value.toLocaleString()}</p>
          <p className="text-tg-muted text-[11px] font-medium">{k.sub}</p>
        </div>
      ))}
    </div>
  )
}

function UserGrowthChart({ data }: { data: Array<{ date: string; count: number }> }) {
  if (!data.length) return null
  const cumulative = data.reduce<Array<{ date: string; total: number }>>((acc, d) => {
    const prev = acc.length > 0 ? acc[acc.length - 1].total : 0
    acc.push({ date: d.date.slice(5), total: prev + d.count })
    return acc
  }, [])

  return (
    <ChartCard title={tr('Рост пользователей')} subtitle={tr('За 30 дней')} icon={TrendingUp}>
      <ResponsiveContainer width="100%" height={180}>
        <AreaChart data={cumulative} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="userGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={OK_COLOR} stopOpacity={0.3} />
              <stop offset="100%" stopColor={OK_COLOR} stopOpacity={0} />
            </linearGradient>
          </defs>
          <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#8b8b8b' }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fontSize: 10, fill: '#8b8b8b' }} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={{ background: '#1a1d24', border: '1px solid #2a2d34', borderRadius: 10, fontSize: 12 }} labelStyle={{ color: '#8b8b8b' }} />
          <Area type="monotone" dataKey="total" stroke={OK_COLOR} strokeWidth={2} fill="url(#userGrad)" />
        </AreaChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function TournamentGrowthChart({ data }: { data: Array<{ date: string; count: number }> }) {
  if (!data.length) return null
  const formatted = data.map((d) => ({ date: d.date.slice(5), count: d.count }))

  return (
    <ChartCard title={tr('Турниры')} subtitle={tr('За 30 дней')} icon={Trophy}>
      <ResponsiveContainer width="100%" height={160}>
        <BarChart data={formatted} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
          <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#8b8b8b' }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fontSize: 10, fill: '#8b8b8b' }} axisLine={false} tickLine={false} allowDecimals={false} />
          <Tooltip contentStyle={{ background: '#1a1d24', border: '1px solid #2a2d34', borderRadius: 10, fontSize: 12 }} labelStyle={{ color: '#8b8b8b' }} />
          <Bar dataKey="count" fill="#0e98ba" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

function TournamentsByStatusPie({ data }: { data: Record<string, number> }) {
  const entries = Object.entries(data).filter(([, v]) => v > 0)
  if (!entries.length) return null
  const chartData = entries.map(([name, value]) => ({ name, value }))

  return (
    <MiniPieCard title={tr('По статусу')} data={chartData} />
  )
}

function TournamentsByFormatPie({ data }: { data: Record<string, number> }) {
  const entries = Object.entries(data).filter(([, v]) => v > 0)
  if (!entries.length) return null
  const chartData = entries.map(([name, value]) => ({ name, value }))

  return (
    <MiniPieCard title={tr('По формату')} data={chartData} />
  )
}

function MiniPieCard({ title, data }: { title: string; data: Array<{ name: string; value: number }> }) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-3">
      <p className="text-tg-muted text-[11px] font-semibold uppercase tracking-wider mb-2">{title}</p>
      <ResponsiveContainer width="100%" height={100}>
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={25}
            outerRadius={42}
            dataKey="value"
            strokeWidth={0}
          >
            {data.map((entry, i) => (
              <Cell key={entry.name} fill={STATUS_COLORS[entry.name] ?? ACCENT_COLORS[i % ACCENT_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip contentStyle={{ background: '#1a1d24', border: '1px solid #2a2d34', borderRadius: 8, fontSize: 11 }} />
        </PieChart>
      </ResponsiveContainer>
      <div className="flex flex-wrap gap-x-2 gap-y-1 mt-1">
        {data.map((d, i) => (
          <div key={d.name} className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full" style={{ backgroundColor: STATUS_COLORS[d.name] ?? ACCENT_COLORS[i % ACCENT_COLORS.length] }} />
            <span className="text-tg-muted text-[9px]">{d.name}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function LevelDistribution({ data }: { data: Record<string, number> }) {
  const levels = ['D-', 'D', 'D+', 'C-', 'C', 'C+']
  const max = Math.max(...levels.map((l) => data[l] ?? 0), 1)

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-3">
        <BarChart3 className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <p className="text-tg-text text-sm font-bold">{tr('Уровни игроков')}</p>
      </div>
      <div className="space-y-2">
        {levels.map((level, i) => {
          const count = data[level] ?? 0
          const pct = max > 0 ? (count / max) * 100 : 0
          return (
            <div key={level} className="flex items-center gap-3">
              <span className="text-tg-text font-bold text-xs w-6 text-right">{level}</span>
              <div className="flex-1 h-6 bg-tg-secondary rounded-md overflow-hidden relative">
                <div
                  className="h-full rounded-md transition-all duration-700"
                  style={{
                    width: `${pct}%`,
                    background: `linear-gradient(90deg, ${ACCENT_COLORS[i % ACCENT_COLORS.length]}, ${ACCENT_COLORS[(i + 1) % ACCENT_COLORS.length]})`,
                  }}
                />
                <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[11px] font-bold text-tg-muted">
                  {count}
                </span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function PaymentsOverview({ data }: { data: AdminDashboardData['payments'] }) {
  const stats = [
    { label: 'GMV', value: formatAmount(data.gmv), icon: DollarSign, color: OK_COLOR },
    { label: tr('Средний чек'), value: formatAmount(data.avg_amount), icon: Zap, color: '#0e98ba' },
    { label: tr('Рефанды'), value: `${data.refunds_count} (${formatAmount(data.refunds_sum)})`, icon: RefreshCw, color: '#ef4444' },
    { label: tr('Комиссия'), value: `${data.total_fees.toFixed(2)} AED`, icon: CreditCard, color: '#f59e0b' },
  ]

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-4">
        <CreditCard className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <p className="text-tg-text text-sm font-bold">{tr('Платежи')}</p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        {stats.map((s) => (
          <div key={s.label} className="flex items-start gap-2">
            <div className="w-7 h-7 rounded-lg flex items-center justify-center mt-0.5" style={{ backgroundColor: `${s.color}15` }}>
              <s.icon className="w-3.5 h-3.5" style={{ color: s.color }} strokeWidth={2} />
            </div>
            <div>
              <p className="text-tg-muted text-[10px] font-semibold uppercase">{s.label}</p>
              <p className="text-tg-text text-sm font-extrabold leading-tight">{s.value}</p>
            </div>
          </div>
        ))}
      </div>
      {Object.keys(data.by_status).length > 0 && (
        <div className="mt-3 pt-3 border-t border-tg-border flex flex-wrap gap-2">
          {Object.entries(data.by_status).map(([st, cnt]) => (
            <span
              key={st}
              className="text-[10px] font-bold px-2 py-1 rounded-full"
              style={{
                backgroundColor: `${STATUS_COLORS[st] ?? '#6b7280'}20`,
                color: STATUS_COLORS[st] ?? '#6b7280',
              }}
            >
              {st}: {cnt}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

function TopPlayersTable({ players }: { players: AdminDashboardData['users']['top_players'] }) {
  const navigate = useNavigate()
  if (!players.length) return null

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-3">
        <Award className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <p className="text-tg-text text-sm font-bold">{tr('Топ игроки')}</p>
      </div>
      <div className="space-y-2">
        {players.map((p, i) => (
          <button key={p.id} onClick={() => navigate(`/admin/users/${p.id}`)} className="w-full flex items-center gap-3 text-left active:opacity-70">
            <span className={`w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-extrabold ${
              i === 0 ? 'bg-yellow-500/20 text-yellow-500' :
              i === 1 ? 'bg-gray-400/20 text-gray-400' :
              i === 2 ? 'bg-amber-700/20 text-amber-600' :
              'bg-tg-secondary text-tg-muted'
            }`}>
              {i + 1}
            </span>
            <div className="flex-1 min-w-0">
              <p className="text-tg-text text-sm font-bold truncate">{p.name}</p>
              <p className="text-tg-muted text-[10px]">
                {p.level} · {p.games} {tr('игр')} · {p.wins} {tr('побед')} · ★{p.rating}
              </p>
            </div>
            <span className="text-tg-accent text-sm font-extrabold">{p.games}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

function RecentTournaments({ tournaments }: { tournaments: AdminDashboardData['tournaments']['recent'] }) {
  const navigate = useNavigate()
  if (!tournaments.length) return null

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-3">
        <LayoutGrid className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <p className="text-tg-text text-sm font-bold">{tr('Последние турниры')}</p>
      </div>
      <div className="space-y-2">
        {tournaments.map((t) => (
          <button key={t.id} onClick={() => navigate(`/admin/tournaments/${t.id}`)} className="w-full flex items-center gap-3 py-1 text-left active:opacity-70">
            <div className="flex-1 min-w-0">
              <p className="text-tg-text text-sm font-bold truncate">{t.title}</p>
              <p className="text-tg-muted text-[10px]">{t.date} · {t.format}</p>
            </div>
            <span
              className="text-[10px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap"
              style={{
                backgroundColor: `${STATUS_COLORS[t.status] ?? '#6b7280'}20`,
                color: STATUS_COLORS[t.status] ?? '#6b7280',
              }}
            >
              {t.status}
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}

function RecentPayments({ payments }: { payments: AdminDashboardData['payments']['recent'] }) {
  const navigate = useNavigate()
  if (!payments.length) return null

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-3">
        <CreditCard className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <p className="text-tg-text text-sm font-bold flex-1">{tr('Последние платежи')}</p>
        <button onClick={() => navigate('/admin/payments')} className="text-tg-accent text-xs font-bold active:opacity-70">
          {tr('Все →')}
        </button>
      </div>
      <div className="space-y-2">
        {payments.map((p) => (
          <div key={p.id} className="flex items-center gap-3 py-1">
            <div className="flex-1 min-w-0">
              <p className="text-tg-text text-sm font-bold">
                #{p.id} {p.tournament_id ? `· ${tr('Турнир')} #${p.tournament_id}` : ''}
              </p>
              <p className="text-tg-muted text-[10px]">
                User #{p.user_id} · {p.created_at ? new Date(p.created_at).toLocaleDateString(locale()) : '—'}
              </p>
            </div>
            <div className="text-right">
              <p className="text-tg-text text-sm font-extrabold">{formatAmount(p.amount, p.currency)}</p>
              <span
                className="text-[9px] font-bold px-1.5 py-0.5 rounded-full"
                style={{
                  backgroundColor: `${STATUS_COLORS[p.status] ?? '#6b7280'}20`,
                  color: STATUS_COLORS[p.status] ?? '#6b7280',
                }}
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

function ChartCard({ title, subtitle, icon: Icon, children }: {
  title: string; subtitle: string; icon: React.ElementType; children: React.ReactNode
}) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center gap-2 mb-3">
        <Icon className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <div>
          <p className="text-tg-text text-sm font-bold leading-none">{title}</p>
          <p className="text-tg-muted text-[10px] font-medium">{subtitle}</p>
        </div>
      </div>
      {children}
    </div>
  )
}
