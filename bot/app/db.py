"""SQLite: чаты (Viber и Telegram), клиентки, визиты, оценки, рассылки «мы скучаем»."""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .config import Config

FMT = "%Y-%m-%dT%H:%M:%S"

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
  channel TEXT NOT NULL, chat_id TEXT NOT NULL, name TEXT,
  state TEXT, data TEXT, demo_admin INTEGER DEFAULT 0,
  PRIMARY KEY (channel, chat_id)
);
CREATE TABLE IF NOT EXISTS clients (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, phone TEXT UNIQUE,
  channel TEXT, chat_id TEXT, source TEXT,
  created_at TEXT NOT NULL,
  winback_proposed_at TEXT, winback_sent_at TEXT, bonus TEXT
);
CREATE TABLE IF NOT EXISTS visits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
  at TEXT NOT NULL, discount INTEGER DEFAULT 0,
  rate_asked INTEGER DEFAULT 0, rating INTEGER, correction_sent INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  client_id INTEGER, visit_id INTEGER, rating INTEGER, text TEXT, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS winback_batches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  client_ids TEXT NOT NULL, created_at TEXT NOT NULL, status TEXT DEFAULT 'pending'
);
CREATE INDEX IF NOT EXISTS visits_client ON visits(client_id, at);
"""


def ts(d: datetime) -> str:
    return d.strftime(FMT)


def parse(s: str) -> datetime:
    return datetime.strptime(s, FMT)


def norm_phone(s: str | None) -> str | None:
    """«+375 (29) 210-39-49», «8029...», «29 2103949» -> «375292103949». None, если не похоже на номер."""
    if not s:
        return None
    d = re.sub(r"\D", "", s)
    if d.startswith("80") and len(d) == 11:
        d = "375" + d[2:]
    elif len(d) == 9:
        d = "375" + d
    return d if 10 <= len(d) <= 15 else None


def fmt_phone(p: str | None) -> str:
    if p and len(p) == 12 and p.startswith("375"):
        return f"+375 {p[3:5]} {p[5:8]}-{p[8:10]}-{p[10:]}"
    return f"+{p}" if p else "-"


@dataclass
class Client:
    id: int
    name: str
    phone: str | None
    channel: str | None
    chat_id: str | None
    source: str | None
    created_at: datetime
    winback_proposed_at: datetime | None
    winback_sent_at: datetime | None
    bonus: str | None

    @property
    def subscribed(self) -> bool:
        return bool(self.channel and self.chat_id)


@dataclass
class Visit:
    id: int
    client_id: int
    at: datetime
    discount: int
    rate_asked: int
    rating: int | None
    correction_sent: int


def _client(r) -> Client | None:
    if r is None:
        return None
    return Client(r["id"], r["name"], r["phone"], r["channel"], r["chat_id"], r["source"], parse(r["created_at"]),
                  parse(r["winback_proposed_at"]) if r["winback_proposed_at"] else None,
                  parse(r["winback_sent_at"]) if r["winback_sent_at"] else None, r["bonus"])


def _visit(r) -> Visit | None:
    if r is None:
        return None
    return Visit(r["id"], r["client_id"], parse(r["at"]), r["discount"], r["rate_asked"], r["rating"], r["correction_sent"])


class Repo:
    def __init__(self, cfg: Config, path: str | None = None):
        self.cfg = cfg
        path = path or cfg.db_path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)

    # ---------- чаты ----------
    def ensure_chat(self, channel: str, chat_id: str, name: str | None) -> sqlite3.Row:
        self.conn.execute("INSERT OR IGNORE INTO chats(channel, chat_id, name) VALUES (?,?,?)", (channel, chat_id, name))
        if name:
            self.conn.execute("UPDATE chats SET name=? WHERE channel=? AND chat_id=?", (name, channel, chat_id))
        self.conn.commit()
        return self.get_chat(channel, chat_id)

    def get_chat(self, channel: str, chat_id: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM chats WHERE channel=? AND chat_id=?", (channel, chat_id)).fetchone()

    def set_state(self, channel: str, chat_id: str, state: str | None, data: dict | None = None) -> None:
        self.conn.execute("UPDATE chats SET state=?, data=? WHERE channel=? AND chat_id=?",
                          (state, json.dumps(data or {}, ensure_ascii=False), channel, chat_id))
        self.conn.commit()

    def get_state(self, channel: str, chat_id: str) -> tuple[str | None, dict]:
        r = self.get_chat(channel, chat_id)
        if not r:
            return None, {}
        return r["state"], json.loads(r["data"] or "{}")

    def set_demo_admin(self, channel: str, chat_id: str, on: bool) -> None:
        self.conn.execute("UPDATE chats SET demo_admin=? WHERE channel=? AND chat_id=?", (int(on), channel, chat_id))
        self.conn.commit()

    def is_admin(self, channel: str, chat_id: str) -> bool:
        if chat_id in self.cfg.admins.get(channel, set()):
            return True
        r = self.get_chat(channel, chat_id)
        return bool(r and r["demo_admin"] and self.cfg.demo_mode)

    def admin_chats(self) -> list[tuple[str, str]]:
        res = {(ch, i) for ch, ids in self.cfg.admins.items() for i in ids}
        if self.cfg.demo_mode:
            res |= {(r["channel"], r["chat_id"]) for r in self.conn.execute("SELECT * FROM chats WHERE demo_admin=1")}
        return sorted(res)

    # ---------- клиентки ----------
    def add_client(self, name: str, phone: str | None, source: str, now: datetime,
                   channel: str | None = None, chat_id: str | None = None) -> Client:
        cur = self.conn.execute(
            "INSERT INTO clients(name, phone, channel, chat_id, source, created_at) VALUES (?,?,?,?,?,?)",
            (name, phone, channel, chat_id, source, ts(now)))
        self.conn.commit()
        return self.get_client(cur.lastrowid)

    def get_client(self, cid: int) -> Client | None:
        return _client(self.conn.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone())

    def client_by_phone(self, phone: str | None) -> Client | None:
        if not phone:
            return None
        return _client(self.conn.execute("SELECT * FROM clients WHERE phone=?", (phone,)).fetchone())

    def client_by_chat(self, channel: str, chat_id: str) -> Client | None:
        return _client(self.conn.execute("SELECT * FROM clients WHERE channel=? AND chat_id=?",
                                         (channel, chat_id)).fetchone())

    def link_chat(self, cid: int, channel: str, chat_id: str) -> Client:
        # один чат - одна клиентка: снимаем привязку с прежней записи
        self.conn.execute("UPDATE clients SET channel=NULL, chat_id=NULL WHERE channel=? AND chat_id=? AND id<>?",
                          (channel, chat_id, cid))
        self.conn.execute("UPDATE clients SET channel=?, chat_id=? WHERE id=?", (channel, chat_id, cid))
        self.conn.commit()
        return self.get_client(cid)

    def update_client(self, cid: int, **fields) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        vals = [ts(v) if isinstance(v, datetime) else v for v in fields.values()]
        self.conn.execute(f"UPDATE clients SET {cols} WHERE id=?", (*vals, cid))
        self.conn.commit()

    def delete_client(self, cid: int) -> None:
        self.conn.execute("DELETE FROM visits WHERE client_id=?", (cid,))
        self.conn.execute("DELETE FROM feedback WHERE client_id=?", (cid,))
        self.conn.execute("DELETE FROM clients WHERE id=?", (cid,))
        self.conn.commit()

    def clients(self) -> list[Client]:
        return [_client(r) for r in self.conn.execute("SELECT * FROM clients ORDER BY id")]

    # ---------- визиты ----------
    def add_visit(self, cid: int, at: datetime, discount: int = 0) -> Visit:
        cur = self.conn.execute("INSERT INTO visits(client_id, at, discount) VALUES (?,?,?)", (cid, ts(at), discount))
        self.conn.commit()
        return self.get_visit(cur.lastrowid)

    def get_visit(self, vid: int) -> Visit | None:
        return _visit(self.conn.execute("SELECT * FROM visits WHERE id=?", (vid,)).fetchone())

    def visits(self, cid: int) -> list[Visit]:
        return [_visit(r) for r in self.conn.execute("SELECT * FROM visits WHERE client_id=? ORDER BY at, id", (cid,))]

    def visit_count(self, cid: int) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM visits WHERE client_id=?", (cid,)).fetchone()[0]

    def last_visit(self, cid: int) -> Visit | None:
        return _visit(self.conn.execute("SELECT * FROM visits WHERE client_id=? ORDER BY at DESC, id DESC LIMIT 1",
                                        (cid,)).fetchone())

    def update_visit(self, vid: int, **fields) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self.conn.execute(f"UPDATE visits SET {cols} WHERE id=?", (*fields.values(), vid))
        self.conn.commit()

    def all_visits(self) -> list[Visit]:
        return [_visit(r) for r in self.conn.execute("SELECT * FROM visits ORDER BY at")]

    def shift_client_back(self, cid: int, seconds: int) -> None:
        """Демо: «прошло N времени» - сдвигаем визиты клиентки в прошлое."""
        for v in self.visits(cid):
            at = v.at - timedelta(seconds=seconds)
            self.conn.execute("UPDATE visits SET at=? WHERE id=?", (ts(at), v.id))
        self.conn.commit()

    # ---------- отзывы ----------
    def add_feedback(self, cid: int, vid: int | None, rating: int | None, text: str | None, now: datetime) -> None:
        self.conn.execute("INSERT INTO feedback(client_id, visit_id, rating, text, at) VALUES (?,?,?,?,?)",
                          (cid, vid, rating, text, ts(now)))
        self.conn.commit()

    def feedback_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM feedback WHERE text IS NOT NULL").fetchone()[0]

    # ---------- «мы скучаем» ----------
    def create_batch(self, ids: list[int], now: datetime) -> int:
        cur = self.conn.execute("INSERT INTO winback_batches(client_ids, created_at) VALUES (?,?)",
                                (json.dumps(ids), ts(now)))
        self.conn.commit()
        return cur.lastrowid

    def get_batch(self, bid: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM winback_batches WHERE id=?", (bid,)).fetchone()

    def close_batch(self, bid: int, status: str) -> None:
        self.conn.execute("UPDATE winback_batches SET status=? WHERE id=?", (status, bid))
        self.conn.commit()
