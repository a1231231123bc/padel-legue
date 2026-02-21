"""
Seed script — мок данные для разработки.
Перед продом: DELETE FROM booking_players; DELETE FROM bookings; DELETE FROM courts; DELETE FROM users;
"""
import asyncio
from datetime import date, time

from sqlalchemy import text
from app.database import AsyncSessionFactory, engine
from app.models import Court, User, Booking, BookingPlayer
from app.models.booking import BookingStatus


COURTS = [
    {
        "name": "Корт A — Крытый",
        "description": "Профессиональный крытый корт с климат-контролем. Искусственная трава последнего поколения.",
        "court_type": "indoor",
        "surface": "artificial_grass",
        "price_per_hour": 150.0,
        "currency": "AED",
        "capacity": 4,
        "rating": 4.9,
        "reviews_count": 128,
        "amenities": ["shower", "parking", "cafe", "equipment_rental"],
        "image_url": None,
        "is_active": True,
        "open_time": "08:00",
        "close_time": "22:00",
        "slot_duration": 60,
    },
    {
        "name": "Корт B — Открытый",
        "description": "Открытый корт с профессиональным освещением для вечерних игр.",
        "court_type": "outdoor",
        "surface": "artificial_grass",
        "price_per_hour": 120.0,
        "currency": "AED",
        "capacity": 4,
        "rating": 4.7,
        "reviews_count": 94,
        "amenities": ["parking", "shower"],
        "image_url": None,
        "is_active": True,
        "open_time": "07:00",
        "close_time": "23:00",
        "slot_duration": 60,
    },
    {
        "name": "Корт C — VIP Крытый",
        "description": "Элитный корт для требовательных игроков. Видеоразбор, тренер по запросу.",
        "court_type": "indoor",
        "surface": "artificial_grass",
        "price_per_hour": 250.0,
        "currency": "AED",
        "capacity": 4,
        "rating": 5.0,
        "reviews_count": 42,
        "amenities": ["shower", "parking", "cafe", "equipment_rental", "locker"],
        "image_url": None,
        "is_active": True,
        "open_time": "09:00",
        "close_time": "21:00",
        "slot_duration": 60,
    },
    {
        "name": "Корт D — Открытый",
        "description": "Бюджетный открытый корт. Отличный вид на город.",
        "court_type": "outdoor",
        "surface": "concrete",
        "price_per_hour": 80.0,
        "currency": "AED",
        "capacity": 4,
        "rating": 4.3,
        "reviews_count": 67,
        "amenities": ["parking"],
        "image_url": None,
        "is_active": True,
        "open_time": "06:00",
        "close_time": "22:00",
        "slot_duration": 60,
    },
]

USERS = [
    {
        "telegram_id": 12345,
        "username": "aleksey_l",
        "first_name": "Алексей",
        "last_name": "Лебедев",
        "games_count": 24,
        "wins_count": 18,
        "rating": 4.8,
    },
    {
        "telegram_id": 22222,
        "username": "maria_p",
        "first_name": "Мария",
        "last_name": "Петрова",
        "games_count": 15,
        "wins_count": 9,
        "rating": 4.5,
    },
    {
        "telegram_id": 33333,
        "username": "sergey_k",
        "first_name": "Сергей",
        "last_name": "Козлов",
        "games_count": 31,
        "wins_count": 20,
        "rating": 4.9,
    },
    {
        "telegram_id": 44444,
        "username": "dmitry_m",
        "first_name": "Дмитрий",
        "last_name": "Михайлов",
        "games_count": 12,
        "wins_count": 7,
        "rating": 4.6,
    },
]


async def seed() -> None:
    async with AsyncSessionFactory() as session:
        # Check already seeded
        result = await session.execute(text("SELECT COUNT(*) FROM courts"))
        count = result.scalar()
        if count and count > 0:
            print(f"Already seeded ({count} courts). Skipping.")
            return

        print("Seeding courts...")
        courts = []
        for data in COURTS:
            court = Court(**data)
            session.add(court)
            courts.append(court)
        await session.flush()

        print("Seeding users...")
        users = []
        for data in USERS:
            user = User(**data)
            session.add(user)
            users.append(user)
        await session.flush()

        print("Seeding bookings...")
        # Upcoming booking for user 0 (Алексей) on court 0
        b1 = Booking(
            code="PDB-4821",
            court_id=courts[0].id,
            organizer_id=users[0].id,
            date=date(2026, 3, 15),
            start_time=time(15, 0),
            end_time=time(16, 0),
            duration_hours=1,
            status=BookingStatus.confirmed,
            total_price=150.0,
            currency="AED",
            payment_method="card",
            reminder_sent=False,
        )
        session.add(b1)
        await session.flush()

        # Players for b1
        for i, user in enumerate(users[:3]):
            session.add(BookingPlayer(
                booking_id=b1.id,
                user_id=user.id,
                is_confirmed=True,
            ))

        # Another upcoming booking
        b2 = Booking(
            code="PDB-5102",
            court_id=courts[1].id,
            organizer_id=users[0].id,
            date=date(2026, 3, 20),
            start_time=time(18, 0),
            end_time=time(19, 0),
            duration_hours=1,
            status=BookingStatus.confirmed,
            total_price=120.0,
            currency="AED",
            payment_method="card",
            reminder_sent=False,
        )
        session.add(b2)
        await session.flush()

        for user in users:
            session.add(BookingPlayer(
                booking_id=b2.id,
                user_id=user.id,
                is_confirmed=True,
            ))

        # Past booking
        b3 = Booking(
            code="PDB-3301",
            court_id=courts[0].id,
            organizer_id=users[0].id,
            date=date(2026, 3, 8),
            start_time=time(10, 0),
            end_time=time(11, 0),
            duration_hours=1,
            status=BookingStatus.completed,
            total_price=150.0,
            currency="AED",
            payment_method="card",
            reminder_sent=True,
        )
        session.add(b3)
        await session.flush()

        session.add(BookingPlayer(
            booking_id=b3.id,
            user_id=users[0].id,
            is_confirmed=True,
        ))

        await session.commit()
        print("✅ Seed complete!")
        print(f"   Courts: {len(courts)}")
        print(f"   Users:  {len(users)}")
        print(f"   Bookings: 3 (2 upcoming, 1 completed)")


if __name__ == "__main__":
    asyncio.run(seed())
