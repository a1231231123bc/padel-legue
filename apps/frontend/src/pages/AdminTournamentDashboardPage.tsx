import { useQuery } from '@tanstack/react-query'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Users, CreditCard, Wallet, Trophy,
  Clock, MapPin, RefreshCw, CheckCircle2, XCircle,
  UserCheck, UserX, Percent,
} from 'lucide-react'
import { adminApi, type AdminTournamentDashboard } from '@/lib/api'
import { PageSpinner } from '@/components/ui/Spinner'
import { tr, locale } from '@/i18n'

const PAY_METHOD_LABELS: Record<string, { label: string; color: string }> = {
  card: { label: 'Карта', color: '#0e98ba' },
  wallet: { label: 'Кошелёк', color: '#8b5cf6' },
  'wallet+card': { label: 'Кошелёк + Карта', color: '#14b875' },
  none: { label: 'Не оплачено', color: '#ef4444' },
}

const STATUS_COLORS: Record<string, string> = {
  completed: '#14b875',
  active: '#0e98ba',
  registration: '#f59e0b',
  draft: '#6b7280',
  cancelled: '#ef4444',
  confirmed: '#14b875',
  waitlisted: '#f59e0b',
  invited: '#6b7280',
}

function formatFils(fils: number, currency = 'AED'): string {
  return `${(fils / 100).toFixed(2)} ${currency}`
}

export function AdminTournamentDashboardPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const tournamentId = Number(id)

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['admin-tournament-dashboard', tournamentId],
    queryFn: () => adminApi.tournamentDashboard(tournamentId),
    staleTime: 15_000,
    enabled: !!tournamentId,
  })

  if (isLoading) return <PageSpinner />
  if (error || !data) {
    const axErr = error as { response?: { status?: number; data?: { detail?: string } }; message?: string } | null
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

  const { tournament: t, participants, summary: s } = data

  return (
    <div className="pb-8">
      {/* Header */}
      <div className="px-4 pt-4 pb-3 flex items-center gap-3">
        <button onClick={() => navigate(-1)} className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70">
          <ArrowLeft className="w-4 h-4" strokeWidth={2} />
        </button>
        <div className="flex-1 min-w-0">
          <h1 className="text-tg-text text-lg font-extrabold truncate">{t.title}</h1>
          <p className="text-tg-muted text-xs">{t.date} · {t.start_time} · {t.entry_code}</p>
        </div>
        <button
          onClick={() => refetch()}
          className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70"
        >
          <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} strokeWidth={2} />
        </button>
      </div>

      <div className="px-4 space-y-4">
        {/* Tournament info card */}
        <TournamentInfoCard tournament={t} />

        {/* Summary KPIs */}
        <SummaryCards summary={s} />

        {/* Payment breakdown */}
        <PaymentBreakdown summary={s} />

        {/* Participants list */}
        <ParticipantsList participants={participants} />
      </div>
    </div>
  )
}

function TournamentInfoCard({ tournament: t }: { tournament: AdminTournamentDashboard['tournament'] }) {
  const price = t.format_settings?.participation_price_aed
    ?? t.format_settings?.participation_price
    ?? t.format_settings?.entry_fee
    ?? t.format_settings?.price_per_player
    ?? t.format_settings?.price

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <Trophy className="w-4 h-4 text-tg-accent" strokeWidth={2} />
          <span className="text-tg-text text-sm font-bold">{tr('Информация')}</span>
        </div>
        <span
          className="text-[10px] font-bold px-2.5 py-1 rounded-full"
          style={{
            backgroundColor: `${STATUS_COLORS[t.status] ?? '#6b7280'}20`,
            color: STATUS_COLORS[t.status] ?? '#6b7280',
          }}
        >
          {t.status}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-y-2 gap-x-4 text-sm">
        <InfoRow icon={Users} label={tr('Организатор')} value={t.organizer_name} />
        <InfoRow icon={MapPin} label={tr('Площадка')} value={t.venue_name || '—'} />
        <InfoRow icon={Clock} label={tr('Формат')} value={t.format} />
        <InfoRow icon={Users} label={tr('Макс. участников')} value={String(t.max_participants)} />
        <InfoRow icon={Trophy} label={tr('Уровни')} value={`${t.min_level} – ${t.max_level}`} />
        <InfoRow icon={CreditCard} label={tr('Цена')} value={price ? `${price} AED` : tr('Бесплатно')} />
      </div>
    </div>
  )
}

function InfoRow({ icon: Icon, label, value }: { icon: React.ElementType; label: string; value: string }) {
  return (
    <div className="flex items-start gap-2">
      <Icon className="w-3.5 h-3.5 text-tg-muted mt-0.5 flex-shrink-0" strokeWidth={2} />
      <div>
        <p className="text-tg-muted text-[10px] font-semibold uppercase tracking-wider">{label}</p>
        <p className="text-tg-text text-sm font-bold leading-tight">{value}</p>
      </div>
    </div>
  )
}

function SummaryCards({ summary: s }: { summary: AdminTournamentDashboard['summary'] }) {
  const kpis = [
    { icon: Users, label: tr('Всего'), value: s.total_participants, color: '#14b875' },
    { icon: UserCheck, label: tr('Подтв.'), value: s.confirmed, color: '#0e98ba' },
    { icon: UserX, label: tr('Ожидание'), value: s.waitlisted, color: '#f59e0b' },
    { icon: Percent, label: tr('Заполнение'), value: `${s.fill_rate}%`, color: '#8b5cf6' },
  ]

  return (
    <div className="grid grid-cols-4 gap-2">
      {kpis.map((k) => (
        <div key={k.label} className="bg-tg-card border border-tg-border rounded-tg p-3 text-center">
          <k.icon className="w-4 h-4 mx-auto mb-1" style={{ color: k.color }} strokeWidth={2} />
          <p className="text-tg-text text-lg font-extrabold leading-none">{k.value}</p>
          <p className="text-tg-muted text-[9px] font-semibold uppercase mt-0.5">{k.label}</p>
        </div>
      ))}
    </div>
  )
}

function PaymentBreakdown({ summary: s }: { summary: AdminTournamentDashboard['summary'] }) {
  const total = s.total_participants || 1
  const segments = [
    { label: tr('Карта'), count: s.paid_card, color: '#0e98ba' },
    { label: tr('Кошелёк'), count: s.paid_wallet, color: '#8b5cf6' },
    { label: tr('Не оплачено'), count: s.unpaid, color: '#ef4444' },
  ]

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <CreditCard className="w-4 h-4 text-tg-accent" strokeWidth={2} />
          <span className="text-tg-text text-sm font-bold">{tr('Оплата')}</span>
        </div>
        <span className="text-tg-accent text-sm font-extrabold">{formatFils(s.total_revenue)}</span>
      </div>

      {/* Progress bar */}
      <div className="h-3 rounded-full bg-tg-secondary overflow-hidden flex mb-3">
        {segments.map((seg) => {
          const pct = (seg.count / total) * 100
          if (pct === 0) return null
          return (
            <div
              key={seg.label}
              className="h-full first:rounded-l-full last:rounded-r-full"
              style={{ width: `${pct}%`, backgroundColor: seg.color }}
            />
          )
        })}
      </div>

      <div className="flex items-center justify-between">
        {segments.map((seg) => (
          <div key={seg.label} className="flex items-center gap-1.5">
            <div className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: seg.color }} />
            <span className="text-tg-muted text-[10px] font-semibold">{seg.label}</span>
            <span className="text-tg-text text-[11px] font-extrabold">{seg.count}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function ParticipantsList({ participants }: { participants: AdminTournamentDashboard['participants'] }) {
  if (!participants.length) {
    return (
      <div className="bg-tg-card border border-tg-border rounded-tg p-6 text-center">
        <p className="text-tg-muted text-sm">{tr('Нет участников')}</p>
      </div>
    )
  }

  return (
    <div className="bg-tg-card border border-tg-border rounded-tg overflow-hidden">
      <div className="px-4 py-3 border-b border-tg-border flex items-center gap-2">
        <Users className="w-4 h-4 text-tg-accent" strokeWidth={2} />
        <span className="text-tg-text text-sm font-bold">{tr('Участники')} ({participants.length})</span>
      </div>
      <div className="divide-y divide-tg-border">
        {participants.map((p, i) => (
          <ParticipantRow key={p.participant_id} participant={p} index={i} />
        ))}
      </div>
    </div>
  )
}

function ParticipantRow({ participant: p, index }: { participant: AdminTournamentDashboard['participants'][0]; index: number }) {
  const navigate = useNavigate()
  const payInfo = PAY_METHOD_LABELS[p.pay_method] ?? PAY_METHOD_LABELS.none
  const paymentStatus = p.payment?.status

  return (
    <div className="px-4 py-3 flex items-start gap-3 cursor-pointer active:opacity-70" onClick={() => navigate(`/admin/users/${p.user_id}`)}>
      {/* Index */}
      <span className="w-6 h-6 rounded-full bg-tg-secondary flex items-center justify-center text-[11px] font-extrabold text-tg-muted flex-shrink-0 mt-0.5">
        {index + 1}
      </span>

      {/* Info */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <p className="text-tg-text text-sm font-bold truncate">{p.name}</p>
          <span className="text-tg-muted text-[10px]">{p.level}</span>
        </div>
        <div className="flex items-center gap-2 mt-0.5">
          {p.username && <span className="text-tg-muted text-[10px]">@{p.username}</span>}
          <span className="text-tg-muted text-[10px]">{p.games_count} {tr('игр')} · {p.wins_count} {tr('побед')}</span>
        </div>
        {/* Payment detail */}
        <div className="flex items-center gap-2 mt-1">
          <span
            className="inline-flex items-center gap-1 text-[9px] font-bold px-2 py-0.5 rounded-full"
            style={{ backgroundColor: `${payInfo.color}15`, color: payInfo.color }}
          >
            {p.pay_method === 'none' ? (
              <XCircle className="w-2.5 h-2.5" strokeWidth={2.5} />
            ) : (
              <CheckCircle2 className="w-2.5 h-2.5" strokeWidth={2.5} />
            )}
            {tr(payInfo.label)}
          </span>
          {p.payment && (
            <span className="text-tg-muted text-[9px]">
              {formatFils(p.payment.amount, p.payment.currency)}
              {paymentStatus && paymentStatus !== 'completed' && (
                <span className="ml-1 text-yellow-500">({paymentStatus})</span>
              )}
            </span>
          )}
          {p.wallet_transactions.length > 0 && (
            <span className="text-[9px] text-purple-400 flex items-center gap-0.5">
              <Wallet className="w-2.5 h-2.5" strokeWidth={2} />
              {p.wallet_transactions.map((tx) => `${tx.amount / 100}`).join(', ')} AED
            </span>
          )}
        </div>
      </div>

      {/* Status badge */}
      <div className="flex flex-col items-end gap-1 flex-shrink-0">
        <span
          className="text-[9px] font-bold px-2 py-0.5 rounded-full"
          style={{
            backgroundColor: `${STATUS_COLORS[p.status] ?? '#6b7280'}20`,
            color: STATUS_COLORS[p.status] ?? '#6b7280',
          }}
        >
          {p.status}
        </span>
        {p.payment?.paid_at && (
          <span className="text-tg-muted text-[8px]">
            {new Date(p.payment.paid_at).toLocaleDateString(locale())}
          </span>
        )}
      </div>
    </div>
  )
}
