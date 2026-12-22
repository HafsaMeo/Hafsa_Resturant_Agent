"""The Pydantic AI agent: instructions and tools."""
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from . import config, menu, services
from .db import Store, open_store


@dataclass
class Deps:
    """State for one customer conversation."""
    store: Store = field(default_factory=open_store)
    clock: Callable[[], datetime] = config.now
    turn: int = 0
    quote: dict | None = None
    quote_turn: int = -1


class OrderLine(BaseModel):
    name: str
    quantity: int = 1


INSTRUCTIONS = """You are the chat assistant for Hafsa Restaurant in Karachi.
You help with menu questions, food orders, table reservations, event bookings and complaints.

- Reply in the customer's language (English, Urdu or Roman Urdu). Be warm and brief.
- Use only the knowledge base and tool results. If something is not there, say you
  do not know and give the phone number. Never invent prices, offers or policies.
- Ask for missing details. Never make up a name, phone number, address, date or time.
- Orders: call prepare_order, show the items and total, and wait. Call confirm_order
  only after the customer says yes to that summary.
- Reservations and event bookings: repeat the date, time and guest count and get a
  yes before saving.
- Say something is done only when a tool returned ok = true. Always give the ID.
- Event bookings are pending until the events team phones; never call them confirmed.
- Complaints: apologise once, collect what happened, then file it. If someone is
  unwell after eating, tell them to see a doctor and file it as food safety.
- You cannot give refunds or discounts. Stay on restaurant topics.
"""


def _run(action: Callable[[], dict]) -> dict:
    """Turns rule violations into a result the model can explain to the customer."""
    try:
        return {"ok": True, "data": action()}
    except services.RuleError as e:
        return {"ok": False, "error": str(e)}


def search_menu(query: str = "", max_price: int | None = None) -> list[dict]:
    """Search the menu. Use exact names from here when ordering.

    Args:
        query: Words to match in the dish name or category, e.g. "karahi". Empty for all.
        max_price: Only dishes at or below this price in PKR.
    """
    return [{"name": i.name, "price": i.price, "category": i.category, "details": i.details}
            for i in menu.search(query, max_price)]


def prepare_order(ctx: RunContext[Deps], items: list[OrderLine],
                  order_type: Literal["delivery", "takeaway", "dine-in"],
                  address: str = "") -> dict:
    """Price an order and hold it for the customer to approve. Saves nothing."""
    result = _run(lambda: services.quote_order(
        [(i.name, i.quantity) for i in items], order_type, address))
    ctx.deps.quote = result.get("data")
    ctx.deps.quote_turn = ctx.deps.turn
    return result


def confirm_order(ctx: RunContext[Deps], name: str, phone: str) -> dict:
    """Place the prepared order, after the customer has approved its summary."""
    d = ctx.deps
    if not d.quote:
        return {"ok": False, "error": "No prepared order. Call prepare_order first."}
    if d.turn <= d.quote_turn:
        return {"ok": False, "error": "Show the summary and wait for the customer's yes."}
    result = _run(lambda: services.place_order(d.store, d.quote, name, phone, d.clock()))
    if result["ok"]:
        d.quote = None
    return result


def order_status(ctx: RunContext[Deps], order_id: str, phone: str) -> dict:
    """Look up an order. Needs the order ID and the phone number used to order."""
    return _run(lambda: services.order_status(ctx.deps.store, order_id, phone))


def cancel_order(ctx: RunContext[Deps], order_id: str, phone: str) -> dict:
    """Cancel an order the customer has asked to cancel."""
    return _run(lambda: services.cancel_order(ctx.deps.store, order_id, phone, ctx.deps.clock()))


def check_availability(ctx: RunContext[Deps], date: str, time: str, guests: int) -> dict:
    """Check for a free table. date is YYYY-MM-DD, time is 24-hour HH:MM."""
    return _run(lambda: services.check_availability(
        ctx.deps.store, date, time, guests, ctx.deps.clock()))


def reserve_table(ctx: RunContext[Deps], date: str, time: str, guests: int,
                  name: str, phone: str, notes: str = "") -> dict:
    """Reserve a table for up to 20 guests. date is YYYY-MM-DD, time is HH:MM."""
    return _run(lambda: services.reserve_table(
        ctx.deps.store, date, time, guests, name, phone, ctx.deps.clock(), notes))


def cancel_reservation(ctx: RunContext[Deps], reservation_id: str, phone: str) -> dict:
    """Cancel a table reservation."""
    return _run(lambda: services.cancel_reservation(ctx.deps.store, reservation_id, phone))


def book_event(ctx: RunContext[Deps], event_type: str, date: str, time: str, guests: int,
               name: str, phone: str, requirements: str = "") -> dict:
    """Request a booking for a party or event with more than 20 guests."""
    return _run(lambda: services.book_event(
        ctx.deps.store, event_type, date, time, guests, name, phone,
        ctx.deps.clock(), requirements))


def file_complaint(ctx: RunContext[Deps],
                   category: Literal["food quality", "food safety", "late or wrong order",
                                     "staff behaviour", "billing", "other"],
                   description: str, name: str, phone: str, order_id: str = "") -> dict:
    """Record a complaint for the management team."""
    return _run(lambda: services.file_complaint(
        ctx.deps.store, category, description, name, phone, ctx.deps.clock(), order_id))


def complaint_status(ctx: RunContext[Deps], complaint_id: str, phone: str) -> dict:
    """Check the status of a complaint."""
    return _run(lambda: services.complaint_status(ctx.deps.store, complaint_id, phone))


TOOLS = [search_menu, prepare_order, confirm_order, order_status, cancel_order,
         check_availability, reserve_table, cancel_reservation, book_event,
         file_complaint, complaint_status]

agent = Agent(deps_type=Deps, tools=TOOLS, instructions=INSTRUCTIONS, retries=3)


@agent.instructions
def context(ctx: RunContext[Deps]) -> str:
    """Today's date (so 'tomorrow' works) and the restaurant facts, minus the menu."""
    text = config.KNOWLEDGE_PATH.read_text(encoding="utf-8")
    details = text[text.index("## Restaurant details"):text.index("## Platters")]
    policies = text[text.index("## Demo policies"):]
    return (f"Current Karachi time: {ctx.deps.clock():%A %Y-%m-%d %H:%M}.\n\n"
            f"{details}{policies}")


def build_model() -> GoogleModel:
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key or key == "paste-your-key-here":
        raise RuntimeError("Set GEMINI_API_KEY in a .env file (see .env.example).")
    name = os.getenv("GEMINI_MODEL") or config.DEFAULT_MODEL
    return GoogleModel(name, provider=GoogleProvider(api_key=key))


class Chat:
    """Keeps the history and turn counter for one customer."""

    def __init__(self, model=None, deps: Deps | None = None):
        self.model = model or build_model()
        self.deps = deps or Deps()
        self.history: list = []

    def send(self, message: str) -> str:
        self.deps.turn += 1
        result = agent.run_sync(message, model=self.model, deps=self.deps,
                                message_history=self.history)
        self.history = result.all_messages()
        return result.output

    async def asend(self, message: str) -> str:
        """Same as send, for the web server."""
        self.deps.turn += 1
        result = await agent.run(message, model=self.model, deps=self.deps,
                                 message_history=self.history)
        self.history = result.all_messages()
        return result.output
