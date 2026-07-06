import { useLocation, useNavigate } from 'react-router-dom'

import { CrownIcon, WhistleIcon } from '@/league/icons'
import { hexA, ROLE_COLORS, type RoleKey } from '@/league/theme'
import { PLButton, PLScreen, BackButton } from '@/league/ui'

const COPY: Record<Exclude<RoleKey, 'player'>, { title: string; text: string; Icon: typeof CrownIcon }> = {
  organizer: {
    title: 'Организатор матчей',
    text: 'Ввод кода-приглашения, привязка к лиге и кабинет организатора — в следующем обновлении. Пока можно войти как игрок.',
    Icon: WhistleIcon,
  },
  owner: {
    title: 'Владелец лиги',
    text: 'Создание лиги, бренд, сезоны и дивизионы — в следующем обновлении. Пока можно войти как игрок.',
    Icon: CrownIcon,
  },
}

export function LeagueSoonPage() {
  const navigate = useNavigate()
  const role = ((useLocation().state as { role?: RoleKey } | null)?.role ?? 'owner') as Exclude<
    RoleKey,
    'player'
  >
  const { title, text, Icon } = COPY[role] ?? COPY.owner
  const c = ROLE_COLORS[role]

  return (
    <PLScreen>
      <BackButton onClick={() => navigate('/league/role')} />
      <div className="flex flex-1 flex-col items-center justify-center text-center pl-fade-up">
        <div
          className="mb-6 flex h-[72px] w-[72px] items-center justify-center rounded-[22px]"
          style={{ background: hexA(c, 0.14), color: c }}
        >
          <Icon size={34} />
        </div>
        <h1 className="text-[22px] font-extrabold">{title}</h1>
        <p className="mt-2.5 max-w-[300px] text-[13.5px] leading-[1.5] text-pl-mut">{text}</p>

        <div className="mt-8 w-full">
          <PLButton onClick={() => navigate('/league/level')}>Продолжить как игрок</PLButton>
          <button
            onClick={() => navigate('/league/role')}
            className="mt-2 w-full py-3 text-[14px] font-bold text-pl-mut"
          >
            Выбрать другую роль
          </button>
        </div>
      </div>
    </PLScreen>
  )
}
