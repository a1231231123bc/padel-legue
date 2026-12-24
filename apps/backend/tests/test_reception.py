"""Fees paid at the reception: counted as paid, kept apart from the cash box and Ziina."""

from uuid import uuid4

import pytest

from app.domains.accounting.models import AccountingEntry
from app.domains.journal.describe import _entry_name
from app.domains.payments.services.balance import return_all_fees
from app.domains.payments.services.wallet import get_balance

from .test_accounting import A, _expense, _fee, api, world  # noqa: F401 — fixtures


async def _cash(api):  # noqa: F811
    d = (await api.get(f"{A}/cash")).json()
    return d["total"], d["reception"]


async def test_reception_fee_is_income_but_not_cash(api, world):  # noqa: F811
    r = await _fee(api, world, 0, at_reception=True)
    assert r.status_code == 200 and r.json()["at_reception"]
    await _fee(api, world, 1)
    await _expense(api, world, 5_000)
    assert await _cash(api) == (20_000, 25_000)
    d = (await api.get(world.url)).json()
    assert (d["fees_received"], d["debtors"], d["cash"]) == (50_000, 2, 20_000)
    moves = (await api.get(f"{A}/cash")).json()["moves"]
    assert [m["balance"] for m in moves] == [20_000, 25_000]  # the reception is not in the list
    assert "Взнос, на ресепшене" in (await api.get(f"{A}/export.csv")).text

    assert (await _fee(api, world, 0)).status_code == 409  # already paid
    assert (await api.delete(f"{A}/entries/{r.json()['id']}")).status_code == 200
    assert await _cash(api) == (20_000, 0)
    assert (await api.get(world.url)).json()["debtors"] == 3


async def test_fee_in_parts_and_a_repeated_request(api, world):  # noqa: F811
    body = {"amount": 10_000, "at_reception": True, "request_id": str(uuid4())}
    first = await _fee(api, world, 0, **body)
    assert (await _fee(api, world, 0, **body)).json()["id"] == first.json()["id"]
    await _fee(api, world, 0)  # the rest in cash
    assert await _cash(api) == (15_000, 10_000)
    waived = await _fee(api, world, 1, amount=0, at_reception=True)
    assert not waived.json()["at_reception"]
    assert (await _fee(api, world, 2, at_reception=True, ziina_account=1)).status_code == 422


async def test_cancelled_game_leaves_the_money_at_the_reception(  # noqa: F811
    api, world, session_factory,  # noqa: F811
):
    await _fee(api, world, 0, at_reception=True)
    await _fee(api, world, 1)
    async with session_factory() as s:
        await return_all_fees(s, world.t.id, "off", world.maria.id)
        await s.commit()
        assert [await get_balance(s, p.id) for p in world.players[:2]] == [25_000, 25_000]
    assert await _cash(api) == (25_000, 25_000)
    assert (await api.get(world.url)).json()["fees_received"] == 0


@pytest.mark.parametrize(("kind", "text"), [
    ("fee", "Взнос на ресепшене: 250 AED"),
    ("deposit", "Оплата на ресепшене на баланс игрока: 250 AED"),
])
def test_journal_names_the_place(kind, text):
    assert _entry_name({"kind": kind, "amount": 25_000, "at_reception": True}) == text


def test_old_entries_are_not_at_the_reception():
    assert AccountingEntry.__table__.c.at_reception.server_default is not None
