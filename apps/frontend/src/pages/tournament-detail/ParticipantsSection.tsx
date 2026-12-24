/**
 * Participants list (info tab) — confirmed participants + waitlist.
 * Extracted from TournamentDetailPage in 2026-05; behaviour preserved.
 */
import { Clock, Crown, MessageCircle, X } from 'lucide-react'
import { Avatar } from '@/components/ui/Avatar'
import type { Tournament, TournamentParticipant } from '@/lib/api'
import { cn, LEVEL_RANK } from '@/lib/utils'
import { isBloom } from '@/lib/theme'
import { tr } from '@/i18n'

interface Props {
  tournament: Tournament
  isInvited: boolean
  isOrganizer: boolean
  /** Organizer or admin: may open a Telegram chat with a participant. */
  canMessageParticipants: boolean
  hasTournamentPrice: boolean
  canModerateParticipants: boolean
  isKickingParticipant: boolean
  isLeaving: boolean
  onOpenParticipantChat: (username: string | null | undefined) => void
  onRemoveParticipant: (p: TournamentParticipant) => void
  onKickParticipant: (userId: number, firstName: string) => void
}

export function ParticipantsSection({
  tournament,
  isInvited,
  isOrganizer,
  canMessageParticipants,
  hasTournamentPrice,
  canModerateParticipants,
  isKickingParticipant,
  isLeaving,
  onOpenParticipantChat,
  onRemoveParticipant,
  onKickParticipant,
}: Props) {
  const allParticipants = tournament.participants ?? []
  const confirmed = allParticipants.filter((p) => p.status !== 'waitlisted')
  // Only the label: rights and buttons still follow the game's own organizer.
  const showsOrganizer = (p: TournamentParticipant) =>
    p.user.id === tournament.organizer.id || Boolean(p.user.club_organizer)
  const waitlisted = allParticipants.filter((p) => p.status === 'waitlisted')

  return (
    <div className="flex flex-col">
      {isInvited && (
        <div className="mb-3 p-3 rounded-tg bg-tg-accent/10 border border-tg-accent/30">
          <p className="text-tg-text text-sm font-semibold">{tr('Место освободилось! Вы приглашены.')}</p>
          <p className="text-tg-muted text-xs mt-1">{tr('Нажмите кнопку внизу экрана, чтобы подтвердить участие.')}</p>
        </div>
      )}

      {confirmed.length > 0 ? (
        [...confirmed]
          .sort((a, b) => (LEVEL_RANK[b.user.level] ?? 0) - (LEVEL_RANK[a.user.level] ?? 0))
          .map((p, idx) => ({ p, regNum: idx + 1 }))
          .map(({ p, regNum }, idx, arr) => (
            <div key={p.id}>
              <div className="flex items-center gap-4 py-2.5 min-h-[44px]">
                {isBloom ? (
                  <span className="w-11 shrink-0 text-[30px] leading-none font-semibold text-[#F5689B] opacity-75 tabular-nums">
                    {String(regNum).padStart(2, '0')}
                  </span>
                ) : (
                <Avatar
                  firstName={p.user.first_name}
                  lastName={p.user.last_name}
                  textOnly
                  registrationNumber={regNum}
                  size="md"
                />
                )}
                <div className="flex-1 min-w-0">
                  <p className={cn('text-tg-text truncate whitespace-nowrap', isBloom ? 'text-[16px] font-semibold' : 'text-[15px] font-medium')}>
                    {p.user.first_name} {p.user.last_name ?? ''}
                    <span className={isBloom ? 'text-tg-muted font-semibold' : 'text-tg-muted font-extrabold opacity-90'}> · {p.user.level}</span>
                    {p.status === 'invited' && (
                      <span className="text-tg-accent text-xs ml-1.5">{tr('приглашён')}</span>
                    )}
                    {isOrganizer && hasTournamentPrice && p.paid === false && (
                      <span className="text-amber-500 ml-1.5" title={tr('Ожидает оплаты')}>
                        <Clock className="h-3.5 w-3.5 inline" strokeWidth={2.5} />
                      </span>
                    )}
                  </p>
                  {showsOrganizer(p) && (
                    <p
                      className={isBloom ? 'text-[#F5689B] text-[13px] mt-0.5 inline-flex items-center gap-1' : 'text-tg-muted text-[11px] mt-px inline-flex items-center gap-0.5'}
                      title={tr('Организатор')}
                    >
                      <Crown className={isBloom ? 'h-3.5 w-3.5' : 'h-3 w-3'} strokeWidth={2} />
                      {tr('организатор')}
                    </p>
                  )}
                </div>
                {(canMessageParticipants || canModerateParticipants) && (
                  <div className="inline-flex items-center gap-3 shrink-0">
                    {canMessageParticipants && (
                      <MessageButton username={p.user.username} onOpen={onOpenParticipantChat} />
                    )}
                    {canModerateParticipants && (
                      <button
                        onClick={() => onRemoveParticipant(p)}
                        disabled={
                          isKickingParticipant
                          || (p.user.id === tournament.organizer.id && isLeaving)
                        }
                        className="text-red-500 active:opacity-80 disabled:opacity-40 disabled:cursor-not-allowed"
                        aria-label={
                          p.user.id === tournament.organizer.id
                            ? tr('Выйти из турнира')
                            : tr('Удалить участника')
                        }
                        title={
                          p.user.id === tournament.organizer.id
                            ? tr('Выйти из турнира')
                            : tr('Удалить участника')
                        }
                      >
                        <X className="h-6 w-6" strokeWidth={2.5} />
                      </button>
                    )}
                  </div>
                )}
              </div>
              {idx < arr.length - 1 && (
                <div className={isBloom ? 'border-t border-[#6E3A4C]' : 'ml-[56px] border-t border-[rgba(142,142,147,0.25)]'} />
              )}
            </div>
          ))
      ) : (
        <p className="text-tg-muted text-sm text-center py-4">{tr('Нет участников')}</p>
      )}

      {waitlisted.length > 0 && (
        <>
          <div className="mt-4 mb-2 flex items-center gap-2">
            <Clock className="h-4 w-4 text-tg-muted" strokeWidth={2} />
            <h3 className="text-tg-muted text-sm font-semibold">{tr('Лист ожидания')}</h3>
          </div>
          {waitlisted.map((p, idx) => (
            <div key={p.id}>
              <div className="flex items-center gap-4 py-2 min-h-[40px]">
                <span className="w-[40px] text-center text-tg-muted text-sm font-mono opacity-60">{idx + 1}</span>
                <div className="flex-1 min-w-0 opacity-60">
                  <p className="text-tg-text text-[14px] font-medium truncate whitespace-nowrap">
                    {p.user.first_name} {p.user.last_name ?? ''}
                    <span className="text-tg-muted font-extrabold opacity-90"> · {p.user.level}</span>
                  </p>
                  {showsOrganizer(p) && (
                    <p
                      className="text-tg-muted text-[10px] mt-px inline-flex items-center gap-0.5 opacity-80"
                      title={tr('Организатор')}
                    >
                      <Crown className="h-2.5 w-2.5" strokeWidth={2} />
                      {tr('организатор')}
                    </p>
                  )}
                </div>
                {(canMessageParticipants || canModerateParticipants) && (
                  <div className="inline-flex items-center gap-3 shrink-0">
                    {canMessageParticipants && (
                      <MessageButton username={p.user.username} onOpen={onOpenParticipantChat} />
                    )}
                    {canModerateParticipants && p.user.id !== tournament.organizer.id && (
                      <button
                        onClick={() => onKickParticipant(p.user.id, p.user.first_name)}
                        disabled={isKickingParticipant}
                        className="text-red-500 active:opacity-80 disabled:opacity-40 disabled:cursor-not-allowed"
                        aria-label={tr('Удалить из ожидания')}
                      >
                        <X className="h-5 w-5" strokeWidth={2.5} />
                      </button>
                    )}
                  </div>
                )}
              </div>
              {idx < waitlisted.length - 1 && (
                <div className="ml-[56px] border-t border-[rgba(142,142,147,0.15)]" />
              )}
            </div>
          ))}
        </>
      )}
    </div>
  )
}

function MessageButton({
  username,
  onOpen,
}: {
  username: string | null | undefined
  onOpen: (username: string | null | undefined) => void
}) {
  const hasUsername = !!username?.trim()
  return (
    <button
      type="button"
      onClick={() => onOpen(username)}
      disabled={!hasUsername}
      className="inline-flex items-center gap-1 rounded-full bg-tg-accent/10 px-2.5 py-1 text-[13px] font-semibold text-tg-accent active:opacity-70 disabled:bg-transparent disabled:text-tg-muted disabled:opacity-40 disabled:cursor-not-allowed"
      aria-label={tr('Написать участнику в Telegram')}
      title={hasUsername ? tr('Написать в Telegram') : tr('У участника нет username в Telegram')}
    >
      <MessageCircle className="h-4 w-4" strokeWidth={2} />
      {tr('Написать')}
    </button>
  )
}
