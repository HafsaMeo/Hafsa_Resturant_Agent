"""Reads the menu from the knowledge base, so prices live in one place."""
import re
from dataclasses import dataclass
from functools import lru_cache

from .config import KNOWLEDGE_PATH


@dataclass(frozen=True)
class Item:
    name: str
    price: int
    category: str
    details: str = ""


def _price(text: str) -> int:
    return int(text.replace(",", "").strip())


@lru_cache
def load_menu() -> tuple[Item, ...]:
    items: list[Item] = []
    category, header = "", []
    for line in KNOWLEDGE_PATH.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            category, header = line[3:].strip(), []
        elif category.startswith("Platters") and line.startswith("- "):
            m = re.match(r"- (.+?), ([\d,]+)(.*?): (.+)", line)
            if m:
                items.append(Item(m[1], _price(m[2]), category, m[4]))
        elif line.startswith("|") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if not header or cells[0] in ("Item", "Handi and vegetable"):
                header = cells
                continue
            name, values = cells[0], cells[1:]
            if header[1:] == ["Half", "Full"]:
                items += [Item(f"{name} ({size})", _price(v), category)
                          for size, v in zip(("Half", "Full"), values)]
            elif "/" in values[0]:
                items += _split_variants(name, values[0], category)
            elif " / " in re.sub(r"\(.*?\)", "", name):
                items += [Item(n.strip(), _price(values[0]), category)
                          for n in name.split(" / ")]
            else:
                items.append(Item(name, _price(values[0]), category))
    return tuple(items)


def _split_variants(name: str, value: str, category: str) -> list[Item]:
    """Turns 'Water (large / small) | 199 / 129' into two separate items."""
    prices = [_price(p) for p in value.split("/")]
    group = re.search(r"\(([^)]*/[^)]*)\)", name)
    if group:
        base = name[: group.start()].strip()
        tail = name[group.end():]
        names = [f"{base} ({v.strip()}){tail}" for v in group[1].split("/")]
    else:
        names = [n.strip() for n in name.split("/")]
    return [Item(n, p, category) for n, p in zip(names, prices)]


def find_item(name: str) -> Item | None:
    wanted = name.strip().lower()
    exact = next((i for i in load_menu() if i.name.lower() == wanted), None)
    if exact:
        return exact
    # "Zinger Burger" means "Zinger Burger (fries and coleslaw)" if only one dish fits.
    short = [i for i in load_menu()
             if re.sub(r"\s*\(.*\)$", "", i.name).lower() == wanted]
    return short[0] if len(short) == 1 else None


def search(query: str = "", max_price: int | None = None) -> list[Item]:
    words = query.lower().split()
    return [
        i for i in load_menu()
        if all(w in f"{i.name} {i.category} {i.details}".lower() for w in words)
        and (max_price is None or i.price <= max_price)
    ]
