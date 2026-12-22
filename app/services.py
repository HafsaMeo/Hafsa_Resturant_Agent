"""Business rules. No AI here, so every rule can be tested directly."""
import re
from datetime import date, datetime, timedelta

from . import config, menu
from .db import Store


class RuleError(Exception):
    """A request that breaks a restaurant rule. The message is shown to the model."""


def clean_phone(phone: str) -> str:
    digits = re.sub(r"[\s\-()]", "", phone)
    digits = re.sub(r"^(\+92|0092)", "0", digits)
    if not re.fullmatch(r"03\d{9}", digits):
        raise RuleError("Phone must be a Pakistani mobile number like 03001234567.")
    return digits


def _required(value: str, label: str) -> str:
    if not value or not value.strip():
        raise RuleError(f"{label} is required. Ask the customer for it.")
    return value.strip()


def _owned(store: Store, kind: str, record_id: str, phone: str) -> dict:
    record = store.get(kind, record_id)
    # Same message for both cases, so nobody can probe for other people's IDs.
    if not record or record["phone"] != clean_phone(phone):
        raise RuleError(f"No {kind} found for that ID and phone number.")
    return record


# ---------- Orders ----------

def quote_order(items: list[tuple[str, int]], order_type: str, address: str = "") -> dict:
    """Prices an order from the menu without saving it."""
    if not items:
        raise RuleError("The order has no items.")
    lines = []
    for name, qty in items:
        item = menu.find_item(name)
        if not item:
            close = [i.name for i in menu.search(name)][:8]
            raise RuleError(f"'{name}' is not an exact menu name. "
                            f"Matches: {close or 'none'}. Use search_menu.")
        if not 1 <= qty <= 50:
            raise RuleError("Quantity must be between 1 and 50.")
        lines.append({"name": item.name, "quantity": qty,
                      "unit_price": item.price, "total": item.price * qty})
    subtotal = sum(line["total"] for line in lines)
    fee = 0
    if order_type == "delivery":
        address = _required(address, "Delivery address")
        if subtotal < config.MIN_DELIVERY_ORDER:
            raise RuleError(f"Minimum delivery order is Rs. {config.MIN_DELIVERY_ORDER}; "
                            f"this one is Rs. {subtotal}.")
        fee = config.DELIVERY_FEE
    return {"lines": lines, "order_type": order_type, "address": address.strip(),
            "subtotal": subtotal, "delivery_fee": fee, "total": subtotal + fee}


def place_order(store: Store, quote: dict, name: str, phone: str, now: datetime) -> dict:
    return store.add("order", "ORD", {
        **quote, "name": _required(name, "Customer name"), "phone": clean_phone(phone),
        "status": "received", "created": now.isoformat(),
    })


def order_status(store: Store, order_id: str, phone: str) -> dict:
    return _owned(store, "order", order_id, phone)


def cancel_order(store: Store, order_id: str, phone: str, now: datetime) -> dict:
    order = _owned(store, "order", order_id, phone)
    if order["status"] == "cancelled":
        raise RuleError("This order is already cancelled.")
    age = now - datetime.fromisoformat(order["created"])
    if age > timedelta(minutes=config.ORDER_CANCEL_MINUTES):
        raise RuleError(f"Orders can only be cancelled within {config.ORDER_CANCEL_MINUTES} "
                        f"minutes. Ask the customer to call {config.PHONE}.")
    order["status"] = "cancelled"
    store.update(order)
    return order


# ---------- Table reservations ----------

def _parse(day: str, clock: str) -> datetime:
    try:
        return datetime.strptime(f"{day} {clock}", "%Y-%m-%d %H:%M")
    except ValueError:
        raise RuleError("Use date YYYY-MM-DD and 24-hour time HH:MM.") from None


def _check_slot(store: Store, when: datetime, guests: int, now: datetime) -> None:
    if not 1 <= guests <= config.TABLE_MAX_GUESTS:
        raise RuleError(f"Tables are for 1 to {config.TABLE_MAX_GUESTS} guests. "
                        "Larger groups need an event booking.")
    if config.LAST_SEATING < when.time() < config.OPENS:
        raise RuleError("Seating is from 6:00 PM to 12:30 AM.")
    if when <= now:
        raise RuleError("That time has already passed.")
    if when.date() > now.date() + timedelta(days=config.RESERVE_DAYS_AHEAD):
        raise RuleError(f"Reservations open {config.RESERVE_DAYS_AHEAD} days ahead.")
    window = timedelta(hours=config.SEATING_HOURS)
    taken = sum(r["guests"] for r in store.all("reservation")
                if r["status"] == "confirmed"
                and abs(datetime.fromisoformat(r["when"]) - when) < window)
    if taken + guests > config.SEAT_CAPACITY:
        raise RuleError("No seats left around that time. Offer another time.")


def check_availability(store: Store, day: str, clock: str, guests: int, now: datetime) -> dict:
    _check_slot(store, _parse(day, clock), guests, now)
    return {"available": True, "date": day, "time": clock, "guests": guests}


def reserve_table(store: Store, day: str, clock: str, guests: int,
                  name: str, phone: str, now: datetime, notes: str = "") -> dict:
    when, phone = _parse(day, clock), clean_phone(phone)
    name = _required(name, "Customer name")
    for r in store.all("reservation"):
        if r["phone"] == phone and r["when"] == when.isoformat() and r["status"] == "confirmed":
            return r  # repeated request: do not book twice
    _check_slot(store, when, guests, now)
    return store.add("reservation", "RES", {
        "when": when.isoformat(), "guests": guests, "name": name, "phone": phone,
        "notes": notes, "status": "confirmed",
    })


def cancel_reservation(store: Store, reservation_id: str, phone: str) -> dict:
    record = _owned(store, "reservation", reservation_id, phone)
    record["status"] = "cancelled"
    store.update(record)
    return record


# ---------- Event bookings ----------

def book_event(store: Store, event_type: str, day: str, clock: str, guests: int,
               name: str, phone: str, now: datetime, requirements: str = "") -> dict:
    when = _parse(day, clock)
    if not config.TABLE_MAX_GUESTS < guests <= config.EVENT_MAX_GUESTS:
        raise RuleError(f"Events are for {config.TABLE_MAX_GUESTS + 1} to "
                        f"{config.EVENT_MAX_GUESTS} guests. Smaller groups reserve a table.")
    earliest: date = now.date() + timedelta(days=config.EVENT_MIN_DAYS_AHEAD)
    if when.date() < earliest:
        raise RuleError(f"Events need notice. Earliest date is {earliest.isoformat()}.")
    if config.LAST_SEATING < when.time() < config.OPENS:
        raise RuleError("Events start between 6:00 PM and 12:30 AM.")
    return store.add("event", "EVT", {
        "event_type": _required(event_type, "Event type"), "when": when.isoformat(),
        "guests": guests, "name": _required(name, "Customer name"),
        "phone": clean_phone(phone), "requirements": requirements,
        "status": "pending confirmation",
    })


# ---------- Complaints ----------

def file_complaint(store: Store, category: str, description: str, name: str,
                   phone: str, now: datetime, order_id: str = "") -> dict:
    phone = clean_phone(phone)
    if order_id:
        order_id = _owned(store, "order", order_id, phone)["id"]
    return store.add("complaint", "CMP", {
        "category": category, "description": _required(description, "Description"),
        "name": _required(name, "Customer name"), "phone": phone, "order_id": order_id,
        "priority": "urgent" if category == "food safety" else "normal",
        "status": "open", "created": now.isoformat(),
    })


def complaint_status(store: Store, complaint_id: str, phone: str) -> dict:
    return _owned(store, "complaint", complaint_id, phone)
