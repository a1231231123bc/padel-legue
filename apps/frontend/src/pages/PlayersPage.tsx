import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, ChevronRight, Send, Star, X } from 'lucide-react'
import { useBookingStore } from '@/stores/bookingStore'
import { type User } from '@/lib/api'
import { PageHeader } from '@/components/ui/PageHeader'
import { Avatar } from '@/components/ui/Avatar'
import { cn } from '@/lib/utils'
import { TELEGRAM_BOT_USERNAME } from '@/lib/telegram'
import { tr } from '@/i18n'

// Mock frequent partners — in prod these come from a real API endpoint
const MOCK_PARTNERS: User[] = [
  { id: 2, telegram_id: 22222, username: 'maria_padel', first_name: 'Мария', last_name: 'К.', photo_url: null, level: 'C', role: 'organizer', organizer_approved: true, community_chat_id: null, is_active: true, games_count: 24, wins_count: 18, rating: 4.8 },
  { id: 3, telegram_id: 33333, username: 'sergey_s', first_name: 'Сергей', last_name: 'С.', photo_url: null, level: 'D', role: 'organizer', organizer_approved: true, community_chat_id: null, is_active: true, games_count: 15, wins_count: 9, rating: 4.5 },
  { id: 4, telegram_id: 44444, username: 'dmitry_d', first_name: 'Дмитрий', last_name: 'Д.', photo_url: null, level: 'C-', role: 'organizer', organizer_approved: true, community_chat_id: null, is_active: true, games_count: 8, wins_count: 4, rating: 4.2 },
]

export function PlayersPage() {
  const navigate = useNavigate()
  const { draft, addPlayer, removePlayer } = useBookingStore()
  const [search, setSearch] = useState('')

  const maxPlayers = (draft.court?.capacity ?? 4) - 1 // -1 for the organizer

  const filtered = MOCK_PARTNERS.filter((p) => {
    const q = search.toLowerCase()
    return (
      p.first_name.toLowerCase().includes(q) ||
      (p.last_name ?? '').toLowerCase().includes(q) ||
      (p.username ?? '').toLowerCase().includes(q)
    )
  })

  const isAdded = (id: number) => draft.players.some((p) => p.id === id)
  const canAdd = draft.players.length < maxPlayers

  function toggle(user: User) {
    if (isAdded(user.id)) {
      removePlayer(user.id)
    } else if (canAdd) {
      addPlayer(user)
    }
  }

  return (
    <div className="flex flex-col">
      <PageHeader title={tr('Игроки')} backTo="/booking/datetime" />

      {/* Selected players */}
      <div className="px-4 mb-4">
        <p className="ui-label mb-2">
          {tr('Выбрано')} ({draft.players.length}/{maxPlayers})
        </p>
        <div className="flex gap-3 flex-wrap">
          {/* Organizer slot (always filled — that's "you") */}
          <div className="flex flex-col items-center gap-1">
            <div className="w-12 h-12 rounded-full bg-tg-accent flex items-center justify-center">
              <span className="text-tg-btn-text text-lg font-extrabold">{tr('Я')}</span>
            </div>
            <span className="text-[10px] text-tg-muted">{tr('Вы')}</span>
          </div>

          {draft.players.map((p) => (
            <button key={p.id} onClick={() => removePlayer(p.id)} className="flex flex-col items-center gap-1 active:opacity-70">
              <div className="relative">
                <Avatar firstName={p.first_name} lastName={p.last_name} size="md" />
                <span className="absolute -top-0.5 -right-0.5 w-4 h-4 bg-red-500 rounded-full text-white text-[10px] flex items-center justify-center font-bold">
                  <X className="h-2.5 w-2.5" strokeWidth={2.5} />
                </span>
              </div>
              <span className="text-[10px] text-tg-muted truncate max-w-[48px]">{p.first_name}</span>
            </button>
          ))}

          {/* Empty slots */}
          {Array.from({ length: maxPlayers - draft.players.length }).map((_, i) => (
            <div key={i} className="flex flex-col items-center gap-1">
              <div className="w-12 h-12 rounded-full border-2 border-dashed border-tg-border flex items-center justify-center">
                <span className="text-tg-muted text-xl leading-none">+</span>
              </div>
              <span className="text-[10px] text-tg-muted">{tr('Слот')}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Search */}
      <div className="px-4 mb-4">
        <input
          type="text"
          placeholder={tr('Поиск по имени или @username')}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-full bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 text-tg-text text-sm placeholder:text-tg-muted outline-none focus:border-tg-accent/50 transition-colors"
        />
      </div>

      {/* Partners list */}
      <div className="px-4 mb-2">
        <p className="ui-label mb-2">
          {search ? tr('Результаты поиска') : tr('Частые партнёры')}
        </p>
        <div className="flex flex-col gap-2">
          {filtered.map((user) => {
            const added = isAdded(user.id)
            return (
              <button
                key={user.id}
                onClick={() => toggle(user)}
                disabled={!added && !canAdd}
                className={cn(
                  'flex items-center gap-3 bg-tg-card rounded-tg-sm px-3 py-2.5 transition-opacity active:opacity-70',
                  !added && !canAdd && 'opacity-40 cursor-not-allowed',
                )}
              >
                <Avatar firstName={user.first_name} lastName={user.last_name} size="md" />
                <div className="flex-1 min-w-0 text-left">
                  <p className="ui-body-strong">
                    {user.first_name} {user.last_name ?? ''}
                  </p>
                  <p className="ui-text-secondary">
                    {user.username ? `@${user.username}` : ''} · {user.games_count} {tr('игр')} ·
                    {' '}
                    <span className="inline-flex items-center gap-1">
                      <Star className="h-3 w-3 text-tg-muted" strokeWidth={2} />
                      {user.rating}
                    </span>
                  </p>
                </div>
                <div className={cn(
                  'w-6 h-6 rounded-full border-2 flex items-center justify-center flex-shrink-0 transition-colors',
                  added ? 'bg-tg-accent border-tg-accent' : 'border-tg-border',
                )}>
                  {added && <Check className="text-tg-btn-text h-3.5 w-3.5" strokeWidth={3} />}
                </div>
              </button>
            )
          })}
        </div>
      </div>

      {/* Invite via Telegram */}
      <div className="px-4 mb-4 mt-3">
        <a
          href={`https://t.me/share/url?url=https://t.me/${TELEGRAM_BOT_USERNAME}&text=${encodeURIComponent(tr('Присоединяйся к игре в падел!'))}`}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-3 bg-tg-card border border-tg-border rounded-tg-sm px-3 py-2.5 active:opacity-70"
        >
          <Send className="h-5 w-5 text-tg-muted" strokeWidth={2} />
          <div className="flex-1 text-left">
            <p className="ui-body-strong">{tr('Пригласить из Telegram')}</p>
            <p className="ui-text-secondary">{tr('Поделиться ссылкой')}</p>
          </div>
          <ChevronRight className="h-4 w-4 text-tg-muted" strokeWidth={2.25} />
        </a>
      </div>

      {/* Continue */}
      <div className="px-4 pb-4">
        <button
          onClick={() => navigate('/booking/confirm')}
          className="w-full bg-tg-accent text-tg-btn-text font-extrabold text-[15px] py-3.5 rounded-3xl active:opacity-70"
        >
          {tr('Далее — Подтверждение')}
        </button>
        <button
          onClick={() => navigate('/booking/confirm')}
          className="w-full mt-2 text-tg-muted text-sm py-2 active:opacity-70"
        >
          {tr('Пропустить, буду один')}
        </button>
      </div>
    </div>
  )
}
