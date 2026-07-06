import { useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'

import { authErrorMessage } from '@/lib/api/leagueAuth'
import { leaguesApi, type LeaguePublic } from '@/lib/api/leagues'

import { ChevronIcon, HashIcon, SearchIcon } from '@/league/icons'
import { BRAND, plural } from '@/league/theme'
import { PLScreen, BackButton } from '@/league/ui'

export function LeagueJoinPage() {
  const navigate = useNavigate()
  const level = (useLocation().state as { level?: string } | null)?.level
  const [q, setQ] = useState('')
  const [error, setError] = useState('')
  const [joiningSlug, setJoiningSlug] = useState<string | null>(null)

  const { data: leagues, isLoading } = useQuery({
    queryKey: ['league', 'public-leagues'],
    queryFn: leaguesApi.listPublic,
  })

  const join = useMutation({
    mutationFn: (lg: LeaguePublic) => leaguesApi.join(lg.slug, level),
    onSuccess: (membership, lg) => {
      navigate('/league/done', {
        state: { leagueName: lg.name, level: membership.level, brand: lg.brand ?? BRAND },
        replace: true,
      })
    },
    onError: (err) => {
      setJoiningSlug(null)
      setError(authErrorMessage(err, 'Не удалось вступить'))
    },
  })

  const filtered = useMemo(() => {
    const list = leagues ?? []
    const s = q.trim().toLowerCase()
    if (!s) return list
    return list.filter(
      (l) => l.name.toLowerCase().includes(s) || (l.city ?? '').toLowerCase().includes(s),
    )
  }, [leagues, q])

  return (
    <PLScreen>
      <BackButton onClick={() => navigate('/league/level')} />

      <div className="pl-fade-up">
        <h1 className="text-[22px] font-extrabold leading-tight">Выбери лигу</h1>
        <p className="mt-1 mb-4 text-[13px] leading-[1.5] text-pl-mut">
          Вступи в публичную или введи код.
        </p>

        <div className="mb-3.5 flex items-center gap-2.5 rounded-pl-md border border-pl-line bg-pl-surface2 px-[13px] py-3 text-pl-dim">
          <SearchIcon size={18} />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Поиск лиги или города"
            className="w-full bg-transparent text-[13.5px] text-pl-tx outline-none placeholder:text-pl-dim"
          />
        </div>

        <div className="flex flex-col gap-2.5">
          {isLoading &&
            [0, 1].map((i) => (
              <div key={i} className="h-[66px] animate-pulse rounded-pl-lg bg-pl-surface2" />
            ))}

          {!isLoading &&
            filtered.map((lg) => {
              const brand = lg.brand ?? BRAND
              const busy = join.isPending && joiningSlug === lg.slug
              return (
                <div
                  key={lg.slug}
                  className="relative flex items-center gap-3 overflow-hidden rounded-pl-lg border border-pl-line bg-pl-surface2 p-3"
                >
                  <span className="absolute inset-y-0 left-0 w-1" style={{ background: brand }} />
                  <div
                    className="pl-display flex h-[42px] w-[42px] flex-none items-center justify-center rounded-pl-md text-[19px] font-bold text-white"
                    style={{ background: brand }}
                  >
                    {lg.name.charAt(0)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[14px] font-extrabold">{lg.name}</div>
                    <div className="mt-0.5 text-[12px] text-pl-mut">
                      {[lg.city, `${lg.members_count} ${plural(lg.members_count, 'игрок', 'игрока', 'игроков')}`]
                        .filter(Boolean)
                        .join(' · ')}
                    </div>
                  </div>
                  <button
                    onClick={() => {
                      setError('')
                      setJoiningSlug(lg.slug)
                      join.mutate(lg)
                    }}
                    disabled={join.isPending}
                    className="flex-none rounded-pl-md px-3.5 py-2 text-[12px] font-bold text-white transition active:scale-95 disabled:opacity-60"
                    style={{ background: brand }}
                  >
                    {busy ? '…' : 'Вступить'}
                  </button>
                </div>
              )
            })}

          {!isLoading && filtered.length === 0 && (
            <div className="rounded-pl-lg border border-pl-line bg-pl-surface2 p-6 text-center text-[13px] text-pl-mut">
              Лиги не найдены. Попробуй другой запрос или вступи по коду.
            </div>
          )}

          <button
            onClick={() => setError('Вступление по коду скоро — пока выбери публичную лигу.')}
            className="flex items-center gap-3 rounded-pl-lg border border-dashed border-pl-line2 px-3 py-[13px] text-left"
          >
            <div className="flex h-[38px] w-[38px] flex-none items-center justify-center rounded-pl-md bg-pl-surface3 text-pl-tx">
              <HashIcon size={18} />
            </div>
            <div className="flex-1">
              <div className="text-[13.5px] font-bold">Вступить по коду</div>
              <div className="text-[11.5px] text-pl-mut">Приватная лига</div>
            </div>
            <ChevronIcon size={16} />
          </button>
        </div>

        {error && <p className="mt-3 text-center text-[12px] font-semibold text-pl-warn">{error}</p>}
      </div>
    </PLScreen>
  )
}
