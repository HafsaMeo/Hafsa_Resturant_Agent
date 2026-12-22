"""Settings and demo business rules. Change the rules here."""
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_PATH = ROOT / "data" / "knowledge_base.md"
DB_PATH = ROOT / "data" / "restaurant.db"
TIMEZONE = ZoneInfo("Asia/Karachi")
DEFAULT_MODEL = "gemini-3.8-flash"
PHONE = "0300 0000000"

DELIVERY_FEE = 200
MIN_DELIVERY_ORDER = 1000
ORDER_CANCEL_MINUTES = 10

OPENS = time(18, 0)
LAST_SEATING = time(0, 30)
TABLE_MAX_GUESTS = 20
SEAT_CAPACITY = 100
SEATING_HOURS = 2
RESERVE_DAYS_AHEAD = 30

EVENT_MAX_GUESTS = 700
EVENT_MIN_DAYS_AHEAD = 3


def now() -> datetime:
    """Current Karachi time, without tzinfo so it compares with stored values."""
    return datetime.now(TIMEZONE).replace(tzinfo=None)
