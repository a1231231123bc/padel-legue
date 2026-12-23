import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import {
  ArrowLeft, RefreshCw, CreditCard, Wallet, ChevronLeft, ChevronRight,
  DollarSign, AlertTriangle, CheckCircle2, XCircle, ArrowDownCircle,
} from 'lucide-react'
import { adminApi, type AdminPaymentItem } from '@/lib/api'
import { PageSpinner } from '@/components/ui/Spinner'
import { BLOOM_HEX, isBloom } from '@/lib/theme'
import { tr, locale } from '@/i18n'

// Success / positive colour: PadelBook green, Bloom accent.
const OK_COLOR = isBloom ? BLOOM_HEX.accent : '#14b875'

const STATUS_CONFIG: Record<string, { label: string; color: string; icon: React.ElementType }> = {
  completed: { label: 'Оплачено', color: OK_COLOR, icon: CheckCircle2 },
  refunded: { label: 'Возврат', color: '#8b5cf6', icon: ArrowDownCircle },
  failed: { label: 'Ошибка', color: '#ef4444', icon: XCircle },
  cancelled: { label: 'Отменён', color: '#6b7280', icon: XCircle },
  created: { label: 'Создан', color: '#f59e0b', icon: DollarSign },
  pending: { label: 'В процессе', color: '#0e98ba', icon: DollarSign },
  requires_payment: { label: 'Ожидает оплаты', color: '#f59e0b', icon: DollarSign },
  requires_action: { label: 'Требует действия', color: '#f59e0b', icon: AlertTriangle },
}

const METHOD_LABELS: Record<string, { label: string; color: string }> = {
  card: { label: 'Карта', color: '#0e98ba' },
  wallet: { label: 'Кошелёк', color: OK_COLOR },
  'wallet+card': { label: 'Кошелёк+Карта', color: '#8b5cf6' },
}

const STATUS_FILTERS = [
  { key: '', label: 'Все' },
  { key: 'completed', label: 'Оплачено' },
  { key: 'refunded', label: 'Возвраты' },
  { key: 'failed', label: 'Ошибки' },
  { key: 'cancelled', label: 'Отменённые' },
  { key: 'created', label: 'Созданные' },
]

const TYPE_FILTERS = [
  { key: '', label: 'Все' },
  { key: 'tournament', label: 'Турниры' },
  { key: 'booking', label: 'Букинги' },
  { key: 'wallet', label: 'Кошелёк' },
]

function formatFils(fils: number, currency = 'AED'): string {
  return `${(fils / 100).toFixed(2)} ${currency}`
}

export function AdminPaymentsPage() {
  const navigate = useNavigate()
  const [statusFilter, setStatusFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [page, setPage] = useState(1)

  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['admin-payments', statusFilter, typeFilter, page],
    queryFn: () => adminApi.payments({
      status: statusFilter || undefined,
      type: typeFilter || undefined,
      page,
      per_page: 30,
    }),
    staleTime: 15_000,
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

  const { summary: s } = data

  return (
    <div className="pb-8">
      {/* Header */}
      <div className="px-4 pt-4 pb-3 flex items-center gap-3">
        <button onClick={() => navigate('/admin/dashboard')} className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70">
          <ArrowLeft className="w-4 h-4" strokeWidth={2} />
        </button>
        <div className="flex-1 min-w-0">
          <h1 className="text-tg-text text-lg font-extrabold">{tr('Платежи')}</h1>
          <p className="text-tg-muted text-xs">{s.total_count} {tr('всего')} · {s.completed_count} {tr('оплачено')}</p>
        </div>
        <button onClick={() => refetch()} className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted active:opacity-70">
          <RefreshCw className={`w-4 h-4 ${isFetching ? 'animate-spin' : ''}`} strokeWidth={2} />
        </button>
      </div>

      <div className="px-4 space-y-4">
        {/* Summary KPIs */}
        <div className="grid grid-cols-3 gap-2">
          <KpiCard icon={DollarSign} label="GMV" value={formatFils(s.gmv)} color={OK_COLOR} />
          <KpiCard icon={ArrowDownCircle} label={tr('Возвраты')} value={formatFils(s.refunded_sum)} color="#8b5cf6" />
          <KpiCard icon={XCircle} label={tr('Ошибки')} value={String(s.failed_count)} color="#ef4444" />
        </div>

        {/* Status filter */}
        <div>
          <p className="text-tg-muted text-[10px] font-semibold uppercase mb-1.5">{tr('Статус')}</p>
          <div className="flex gap-1.5 overflow-x-auto pb-1 no-scrollbar">
            {STATUS_FILTERS.map((f) => (
              <button
                key={f.key}
                onClick={() => { setStatusFilter(f.key); setPage(1) }}
                className={`px-3 py-1.5 rounded-full text-xs font-bold whitespace-nowrap transition-colors ${
                  statusFilter === f.key
                    ? 'bg-tg-accent text-white'
                    : 'bg-tg-card border border-tg-border text-tg-muted'
                }`}
              >
                {tr(f.label)}
              </button>
            ))}
          </div>
        </div>

        {/* Type filter */}
        <div>
          <p className="text-tg-muted text-[10px] font-semibold uppercase mb-1.5">{tr('Тип')}</p>
          <div className="flex gap-1.5 overflow-x-auto pb-1 no-scrollbar">
            {TYPE_FILTERS.map((f) => (
              <button
                key={f.key}
                onClick={() => { setTypeFilter(f.key); setPage(1) }}
                className={`px-3 py-1.5 rounded-full text-xs font-bold whitespace-nowrap transition-colors ${
                  typeFilter === f.key
                    ? 'bg-tg-accent text-white'
                    : 'bg-tg-card border border-tg-border text-tg-muted'
                }`}
              >
                {tr(f.label)}
              </button>
            ))}
          </div>
        </div>

        {/* Payments list */}
        <div className="bg-tg-card border border-tg-border rounded-tg overflow-hidden">
          {data.payments.length === 0 ? (
            <div className="px-4 py-8 text-center text-tg-muted text-sm">{tr('Нет платежей')}</div>
          ) : (
            <div className="divide-y divide-tg-border">
              {data.payments.map((p) => (
                <PaymentRow key={p.id} payment={p} navigate={navigate} />
              ))}
            </div>
          )}
        </div>

        {/* Pagination */}
        {data.total_pages > 1 && (
          <div className="flex items-center justify-center gap-4">
            <button
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={page <= 1}
              className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted disabled:opacity-30"
            >
              <ChevronLeft className="w-4 h-4" strokeWidth={2} />
            </button>
            <span className="text-tg-text text-sm font-bold">{page} / {data.total_pages}</span>
            <button
              onClick={() => setPage(p => Math.min(data.total_pages, p + 1))}
              disabled={page >= data.total_pages}
              className="w-9 h-9 rounded-full bg-tg-card border border-tg-border flex items-center justify-center text-tg-muted disabled:opacity-30"
            >
              <ChevronRight className="w-4 h-4" strokeWidth={2} />
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function KpiCard({ icon: Icon, label, value, color }: {
  icon: React.ElementType; label: string; value: string; color: string
}) {
  return (
    <div className="bg-tg-card border border-tg-border rounded-tg p-3 text-center">
      <Icon className="w-4 h-4 mx-auto mb-1" style={{ color }} strokeWidth={2} />
      <p className="text-tg-text text-base font-extrabold leading-none">{value}</p>
      <p className="text-tg-muted text-[8px] font-semibold uppercase mt-0.5">{label}</p>
    </div>
  )
}

function PaymentRow({ payment: p, navigate }: { payment: AdminPaymentItem; navigate: (path: string) => void }) {
  const st = STATUS_CONFIG[p.status] ?? STATUS_CONFIG.created
  const StIcon = st.icon
  const method = METHOD_LABELS[p.method] ?? METHOD_LABELS.card

  return (
    <div className="px-4 py-3 flex items-start gap-3">
      {/* Status icon */}
      <div
        className="w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5"
        style={{ backgroundColor: `${st.color}15` }}
      >
        <StIcon className="w-4 h-4" style={{ color: st.color }} strokeWidth={2} />
      </div>

      {/* Info */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-tg-text text-sm font-bold">#{p.id}</span>
          {p.tournament_title && (
            <button
              onClick={() => p.tournament_id && navigate(`/admin/tournaments/${p.tournament_id}`)}
              className="text-tg-accent text-xs font-semibold truncate max-w-[140px] active:opacity-70"
            >
              {p.tournament_title}
            </button>
          )}
          {!p.tournament_title && p.booking_id && (
            <span className="text-tg-muted text-xs">{tr('Букинг')} #{p.booking_id}</span>
          )}
        </div>

        <div className="flex items-center gap-2 mt-0.5">
          {p.user_name ? (
            <button
              onClick={() => p.user_id && navigate(`/admin/users/${p.user_id}`)}
              className="text-tg-muted text-[11px] active:opacity-70 hover:text-tg-accent truncate max-w-[120px]"
            >
              {p.user_name}
            </button>
          ) : p.user_username ? (
            <button
              onClick={() => p.user_id && navigate(`/admin/users/${p.user_id}`)}
              className="text-tg-muted text-[11px] active:opacity-70 hover:text-tg-accent"
            >
              @{p.user_username}
            </button>
          ) : null}
          <span className="text-tg-muted text-[10px]">
            {p.created_at
              ? new Date(p.created_at).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
              : '—'}
          </span>
        </div>

        {/* Method + wallet breakdown */}
        <div className="flex items-center gap-2 mt-1">
          <span
            className="inline-flex items-center gap-1 text-[9px] font-bold px-2 py-0.5 rounded-full"
            style={{ backgroundColor: `${method.color}15`, color: method.color }}
          >
            {p.method === 'wallet' || p.method === 'wallet+card'
              ? <Wallet className="w-2.5 h-2.5" strokeWidth={2.5} />
              : <CreditCard className="w-2.5 h-2.5" strokeWidth={2.5} />}
            {tr(method.label)}
          </span>
          <span
            className="text-[9px] font-bold px-2 py-0.5 rounded-full"
            style={{ backgroundColor: `${st.color}15`, color: st.color }}
          >
            {tr(st.label)}
          </span>
          {p.fee_amount != null && p.fee_amount > 0 && (
            <span className="text-tg-muted text-[9px]">fee: {p.fee_amount.toFixed(2)}</span>
          )}
        </div>

        {p.error_message && (
          <p className="text-red-400 text-[10px] mt-0.5 truncate">{p.error_message}</p>
        )}
      </div>

      {/* Amount */}
      <div className="text-right flex-shrink-0">
        <p className="text-tg-text text-sm font-extrabold">{formatFils(p.amount, p.currency)}</p>
        {p.wallet_amount > 0 && p.method === 'wallet+card' && (
          <p className="text-tg-muted text-[9px]">
            {tr('кошелёк')} {formatFils(p.wallet_amount)} + {tr('карта')} {formatFils(p.amount - p.wallet_amount)}
          </p>
        )}
      </div>
    </div>
  )
}
