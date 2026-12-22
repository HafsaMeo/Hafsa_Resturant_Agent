from datetime import datetime, timedelta

import mongomock
import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from app import menu, services
from app.agent import TOOLS, Chat, Deps
from app.db import MongoStore, Store

NOW = datetime(2026, 12, 22, 14, 0)
PHONE = "03001234567"


@pytest.fixture(params=["sqlite", "mongo"])
def store(request, tmp_path):
    if request.param == "sqlite":
        return Store(tmp_path / "test.db")
    return MongoStore(database=mongomock.MongoClient().test)


def test_menu_prices():
    assert menu.find_item("Peshawari Chicken Karahi (Half)").price == 2349
    assert menu.find_item("Special Family Platter").price == 17999
    assert menu.find_item("Water (small)").price == 129
    assert menu.find_item("Americano").price == 499
    names = [i.name for i in menu.load_menu()]
    assert len(names) == len(set(names)) > 100


def test_order_total_and_minimum():
    quote = services.quote_order([("Chicken Malai Boti", 2)], "delivery", "DHA Phase 6")
    assert quote["total"] == 2 * 1599 + 200
    with pytest.raises(services.RuleError):
        services.quote_order([("Soft Drink", 1)], "delivery", "DHA")
    with pytest.raises(services.RuleError):
        services.quote_order([("Pizza", 1)], "takeaway")


def test_order_cancel_window_and_privacy(store):
    quote = services.quote_order([("Zinger Burger", 1)], "takeaway")
    order = services.place_order(store, quote, "Ali", "+92 300 1234567", NOW)
    with pytest.raises(services.RuleError):
        services.order_status(store, order["id"], "03111111111")
    with pytest.raises(services.RuleError):
        services.cancel_order(store, order["id"], PHONE, NOW + timedelta(minutes=11))
    assert services.cancel_order(store, order["id"], PHONE, NOW)["status"] == "cancelled"


def test_reservation_rules(store):
    ok = services.reserve_table(store, "2026-12-23", "20:00", 4, "Ali", PHONE, NOW)
    again = services.reserve_table(store, "2026-12-23", "20:00", 4, "Ali", PHONE, NOW)
    assert ok["id"] == again["id"]
    for day, clock, guests in [("2026-12-23", "15:00", 4), ("2026-12-21", "20:00", 4),
                               ("2026-12-23", "20:00", 25), ("2027-03-01", "20:00", 4)]:
        with pytest.raises(services.RuleError):
            services.check_availability(store, day, clock, guests, NOW)


def test_capacity(store):
    for n in range(5):
        services.reserve_table(store, "2026-12-23", "20:00", 20, "A", f"0300000000{n}", NOW)
    with pytest.raises(services.RuleError):
        services.check_availability(store, "2026-12-23", "21:00", 1, NOW)


def test_event_and_complaint(store):
    event = services.book_event(store, "birthday", "2026-12-30", "20:00", 50, "Sara", PHONE, NOW)
    assert event["status"] == "pending confirmation"
    with pytest.raises(services.RuleError):
        services.book_event(store, "birthday", "2026-12-23", "20:00", 50, "Sara", PHONE, NOW)
    complaint = services.file_complaint(store, "food safety", "Felt sick", "Sara", PHONE, NOW)
    assert complaint["priority"] == "urgent"


def scripted(*steps):
    """A fake model that performs the given tool calls or replies, in order."""
    queue = list(steps)

    def reply(messages, info):
        assert {t.name for t in info.function_tools} == {f.__name__ for f in TOOLS}
        step = queue.pop(0)
        part = TextPart(step) if isinstance(step, str) else ToolCallPart(*step)
        return ModelResponse(parts=[part])

    return FunctionModel(reply)


def returns(chat):
    return [p.content for m in chat.history for p in m.parts if isinstance(p, ToolReturnPart)]


def test_agent_needs_customer_yes_before_ordering(store):
    order = {"items": [{"name": "Zinger Burger", "quantity": 2}], "order_type": "takeaway"}
    who = {"name": "Ali", "phone": PHONE}
    chat = Chat(scripted(("prepare_order", order), ("confirm_order", who), "Confirm?",
                         ("confirm_order", who), "Done"),
                Deps(store=store, clock=lambda: NOW))
    chat.send("2 zinger burgers, takeaway. Ali, 03001234567")
    assert returns(chat)[-1]["ok"] is False  # same turn: blocked
    assert store.all("order") == []
    chat.send("yes")
    assert returns(chat)[-1]["ok"] is True
    assert store.all("order")[0]["total"] == 2198
