"""
Скрипт для создания турнира с полным списком участников — для тестирования wait list.
Организатор: mkurmacheva. Турнир в статусе registration с 4/4 участниками.
Запуск: cd apps/backend && python seed_waitlist_tournament.py
"""
import asyncio
from datetime import date, timedelta

from sqlalchemy import select

from app.database import AsyncSessionFactory
from app.models import User
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)

WAITLIST_TEST_TITLE = "Wait List Test — Dubai Padel"


async def seed_waitlist_tournament() -> None:
    async with AsyncSessionFactory() as session:
        # 1. Найти организатора mkurmacheva
        org_result = await session.execute(
            select(User).where(User.username == "mkurmacheva")
        )
        organizer = org_result.scalar_one_or_none()
        if not organizer:
            # Создать dev-организатора, если не залогинен через приложение
            organizer = User(
                telegram_id=99999,
                username="mkurmacheva",
                first_name="Maria",
                last_name="Kurmaceva",
            )
            session.add(organizer)
            await session.flush()
            print("Created dev organizer mkurmacheva (telegram_id=99999)")

        # 2. Проверить, не создан ли уже такой турнир
        existing = await session.execute(
            select(Tournament).where(Tournament.title == WAITLIST_TEST_TITLE)
        )
        if existing.scalar_one_or_none():
            print(f"Tournament '{WAITLIST_TEST_TITLE}' already exists, skipping.")
            await session.commit()
            return

        # 3. Создать турнир: 1 корт = max 4 участника
        tournament = Tournament(
            title=WAITLIST_TEST_TITLE,
            description="Турнир для тестирования wait list. Регистрация полная — новые заявки попадут в лист ожидания.",
            format=TournamentFormat.round_robin,
            status=TournamentStatus.registration,
            date=(date.today() + timedelta(days=10)).isoformat(),
            start_time="10:00:00",
            venue_name="Padel Club JBR",
            courts_count=1,
            max_participants=4,
            organizer_id=organizer.id,
        )
        session.add(tournament)
        await session.flush()

        # 4. Собрать 4 участника (organizer + 3 других, или 4 любых)
        all_users = await session.execute(select(User).limit(20))
        users_pool = list(all_users.scalars().all())

        # Убедиться, что организатор в пуле
        if organizer not in users_pool:
            users_pool.insert(0, organizer)

        # Выбрать 4 участника (organizer первым, остальные — любые)
        participants_to_add = []
        seen_ids = set()
        for u in users_pool:
            if len(participants_to_add) >= 4:
                break
            if u.id in seen_ids:
                continue
            seen_ids.add(u.id)
            participants_to_add.append(u)

        # Если меньше 4 пользователей — создать дополнительных
        while len(participants_to_add) < 4:
            n = len(participants_to_add) + 1
            extra = User(
                telegram_id=99000 + n,
                username=f"waitlist_dev_{n}",
                first_name=f"Participant{n}",
                last_name="Dev",
            )
            session.add(extra)
            await session.flush()
            participants_to_add.append(extra)
            print(f"Created dev participant waitlist_dev_{n}")

        # 5. Добавить всех как confirmed
        for u in participants_to_add:
            tp = TournamentParticipant(
                tournament_id=tournament.id,
                user_id=u.id,
                status=ParticipantStatus.confirmed.value,
                waitlisted_at=None,
            )
            session.add(tp)

        await session.commit()
        print(f"✅ Tournament '{WAITLIST_TEST_TITLE}' created with {len(participants_to_add)}/4 participants (full).")
        print("   Join with another user to test wait list.")


if __name__ == "__main__":
    asyncio.run(seed_waitlist_tournament())
