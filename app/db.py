"""Small SQLite store. Every record is a JSON document with a readable ID."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from . import config


class Store:
    def __init__(self, path: Path | str | None = None):
        self.path = str(path or config.DB_PATH)
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS records "
                       "(n INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, data TEXT)")

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def add(self, kind: str, prefix: str, data: dict) -> dict:
        with closing(self._connect()) as db, db:
            n = db.execute("INSERT INTO records (kind, data) VALUES (?, '')", (kind,)).lastrowid
            record = {"id": f"{prefix}-{1000 + n}", **data}
            db.execute("UPDATE records SET data = ? WHERE n = ?", (json.dumps(record), n))
        return record

    def all(self, kind: str) -> list[dict]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT data FROM records WHERE kind = ? ORDER BY n", (kind,))
            return [json.loads(r[0]) for r in rows]

    def get(self, kind: str, record_id: str) -> dict | None:
        wanted = record_id.strip().upper()
        return next((r for r in self.all(kind) if r["id"] == wanted), None)

    def update(self, record: dict) -> None:
        n = int(record["id"].split("-")[1]) - 1000
        with closing(self._connect()) as db, db:
            db.execute("UPDATE records SET data = ? WHERE n = ?", (json.dumps(record), n))


class MongoStore:
    """Same methods as Store, but keeps records in MongoDB."""

    def __init__(self, uri: str = "", database=None):
        if database is None:
            from pymongo import MongoClient
            client = MongoClient(uri, serverSelectionTimeoutMS=5000)
            client.admin.command("ping")  # fail at startup if the address is wrong
            database = client["hafsa_restaurant"]
        self.db = database

    def add(self, kind: str, prefix: str, data: dict) -> dict:
        counter = self.db.counters.find_one_and_update(
            {"_id": "records"}, {"$inc": {"n": 1}}, upsert=True, return_document=True)
        record = {"id": f"{prefix}-{1000 + counter['n']}", **data}
        self.db[kind].insert_one({"_id": record["id"], **record})
        return record

    def all(self, kind: str) -> list[dict]:
        return list(self.db[kind].find({}, {"_id": 0}))

    def get(self, kind: str, record_id: str) -> dict | None:
        return self.db[kind].find_one({"_id": record_id.strip().upper()}, {"_id": 0})

    def update(self, record: dict) -> None:
        kind = {"ORD": "order", "RES": "reservation", "EVT": "event",
                "CMP": "complaint"}[record["id"].split("-")[0]]
        self.db[kind].replace_one({"_id": record["id"]}, {"_id": record["id"], **record})


def open_store() -> "Store | MongoStore":
    """MongoDB when MONGODB_URI is set, otherwise a local SQLite file."""
    uri = os.getenv("MONGODB_URI", "").strip()
    return MongoStore(uri) if uri else Store()
