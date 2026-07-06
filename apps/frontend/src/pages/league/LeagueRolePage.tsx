import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { CrownIcon, RacketIcon, WhistleIcon } from '@/league/icons'
import { hexA, ROLE_COLORS, type RoleKey } from '@/league/theme'
import { PLButton, PLScreen } from '@/league/ui'

interface RoleDef {
  key: RoleKey
  name: string
  desc: string
  badge?: string
  Icon: typeof RacketIcon
}

const ROLES: RoleDef[] = [
  { key: 'player', name: 'Игрок', desc: 'Записываюсь на матчдэи, слежу за таблицей', Icon: RacketIcon },
  { key: 'organizer', name: 'Организатор', desc: 'Провожу турниры в существующей лиге', badge: 'по коду', Icon: WhistleIcon },
  { key: 'owner', name: 'Владелец лиги', desc: 'Запускаю и веду свою лигу с нуля', Icon: CrownIcon },
]

export function LeagueRolePage() {
  const navigate = useNavigate()
  const [selected, setSelected] = useState<RoleKey>('player')

  const cont = () => {
    if (selected === 'player') navigate('/league/level')
    else navigate('/league/soon', { state: { role: selected } })
  }

  return (
    <PLScreen>
      <div className="pl-fade-up">
        <div className="mb-[22px] flex items-center gap-3 pt-2">
          <div className="h-[5px] flex-1 overflow-hidden rounded-full bg-pl-surface3">
            <div className="h-full w-2/3 rounded-full bg-pl-brand" />
          </div>
          <span className="text-[11px] font-bold text-pl-mut">2 / 3</span>
        </div>

        <h1 className="text-[23px] font-extrabold leading-tight">Как будешь пользоваться?</h1>
        <p className="mt-1.5 mb-[22px] text-[13px] leading-[1.5] text-pl-mut">
          Можно поменять позже в профиле.
        </p>

        <div className="flex flex-col gap-3">
          {ROLES.map(({ key, name, desc, badge, Icon }) => {
            const c = ROLE_COLORS[key]
            const active = selected === key
            return (
              <button
                key={key}
                onClick={() => setSelected(key)}
                className="flex items-center gap-[13px] rounded-pl-lg border p-[15px] text-left transition"
                style={{
                  background: active ? hexA(c, 0.1) : 'var(--pl-surface2)',
                  borderColor: active ? c : 'var(--pl-line)',
                  borderWidth: active ? 1.5 : 1,
                }}
              >
                <div
                  className="flex h-11 w-11 flex-none items-center justify-center rounded-pl-md"
                  style={{ background: hexA(c, 0.14), color: c }}
                >
                  <Icon size={22} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-[7px] text-[15px] font-extrabold">
                    {name}
                    {badge && (
                      <span
                        className="rounded-md px-[7px] py-0.5 text-[10px] font-bold"
                        style={{ background: hexA(c, 0.14), color: c }}
                      >
                        {badge}
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 text-[12px] leading-[1.4] text-pl-mut">{desc}</div>
                </div>
                <span
                  className="flex-none rounded-full"
                  style={{
                    width: 22,
                    height: 22,
                    border: active ? `6px solid ${c}` : '2px solid var(--pl-line2)',
                    background: active ? '#fff' : 'transparent',
                  }}
                />
              </button>
            )
          })}
        </div>

        <div className="mt-5">
          <PLButton onClick={cont}>Продолжить</PLButton>
        </div>
      </div>
    </PLScreen>
  )
}
