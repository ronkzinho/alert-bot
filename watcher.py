"""Page watching logic, independent of Discord so it can be tested on its own."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import aiohttp
from bs4 import BeautifulSoup

USER_AGENT = "alert-bot-demo/1.0 (portfolio sample)"


@dataclass
class Watch:
    id: int
    channel_id: int
    url: str
    selector: str
    label: str
    last_value: str | None


def extract(html: str, selector: str) -> str | None:
    """Text of the first element matching the CSS selector, whitespace-normalised."""
    node = BeautifulSoup(html, "html.parser").select_one(selector)
    if node is None:
        return None
    return " ".join(node.get_text(" ", strip=True).split())


async def fetch_value(session: aiohttp.ClientSession, url: str, selector: str) -> str | None:
    async with session.get(url, headers={"User-Agent": USER_AGENT}, timeout=aiohttp.ClientTimeout(total=20)) as resp:
        resp.raise_for_status()
        return extract(await resp.text(), selector)


class Store:
    """Tiny SQLite store for watches."""

    def __init__(self, path: str | Path = "watches.db"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS watches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL,
                url TEXT NOT NULL,
                selector TEXT NOT NULL,
                label TEXT NOT NULL,
                last_value TEXT
            )"""
        )
        self.db.commit()

    def add(self, channel_id: int, url: str, selector: str, label: str, value: str | None) -> int:
        cur = self.db.execute(
            "INSERT INTO watches (channel_id, url, selector, label, last_value) VALUES (?, ?, ?, ?, ?)",
            (channel_id, url, selector, label, value),
        )
        self.db.commit()
        return cur.lastrowid

    def remove(self, watch_id: int, channel_id: int) -> bool:
        cur = self.db.execute("DELETE FROM watches WHERE id = ? AND channel_id = ?", (watch_id, channel_id))
        self.db.commit()
        return cur.rowcount > 0

    def list(self, channel_id: int | None = None) -> list[Watch]:
        if channel_id is None:
            rows = self.db.execute("SELECT * FROM watches ORDER BY id").fetchall()
        else:
            rows = self.db.execute("SELECT * FROM watches WHERE channel_id = ? ORDER BY id", (channel_id,)).fetchall()
        return [Watch(*row) for row in rows]

    def update_value(self, watch_id: int, value: str | None) -> None:
        self.db.execute("UPDATE watches SET last_value = ? WHERE id = ?", (value, watch_id))
        self.db.commit()


def changed(old: str | None, new: str | None) -> bool:
    """A change worth alerting on. A selector that stops matching (None) is not reported as a change."""
    return new is not None and new != old
