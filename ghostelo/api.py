"""One read-only HTTP client and one SQLite cache. No account tokens or cookies."""

from __future__ import annotations

import json
import re
import sqlite3
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import urljoin

import httpx

BASE = "https://api.chess.com/pub/player/"
NAME = r"[a-zA-Z0-9_-]{1,80}"
URL = re.compile(
    re.escape(BASE) + NAME + r"(?:/games/(?:archives|\d{4}/(?:0[1-9]|1[0-2]))|/stats)?"
)
_SERIAL = Lock()


class Gap(Exception):
    """Evidence is unavailable. Never replace unknown values with a zero."""


class Exhausted(Exception):
    """The next operation would exceed the request budget."""


@dataclass
class Budget:
    limit: int
    used: int = 0

    def spend(self) -> None:
        if self.used >= self.limit:
            raise Exhausted(f"Request limit {self.limit} reached")
        self.used += 1


def endpoint(username: str, suffix: str = "") -> str:
    url = BASE + username.strip().lower() + suffix
    if not re.fullmatch(NAME, username.strip()) or not URL.fullmatch(url):
        raise Gap("Invalid Chess.com username or archive path")
    return url


def retry_delay(value: str, attempt: int) -> float:
    try:
        requested = float(int(value))
    except ValueError:
        try:
            requested = parsedate_to_datetime(value).timestamp() - time.time()
        except (ValueError, TypeError, OverflowError):
            requested = 0
    return max(float(2**attempt), requested)


class Client:
    """Counts actual HTTP attempts. In replay mode charge once per distinct cached URL."""

    def __init__(
        self,
        path: Path | str,
        contact: str,
        limit: int,
        *,
        replay: bool = False,
        refresh: bool = False,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not replay and not re.fullmatch(
            r"(?:[^\s()@]+@[^\s()@]+\.[^\s()@]+|https://[^\s()]+)", contact.strip(), re.ASCII
        ):
            raise ValueError(
                "Provide a real contact email or HTTPS contact page for the User-Agent"
            )
        if not contact.isascii() or any(ord(c) < 32 or ord(c) == 127 for c in contact):
            raise ValueError("Contact must be printable ASCII")
        self.http = httpx.Client(
            headers={"User-Agent": f"GhostELO/1.0 ({contact.strip()})"},
            timeout=30,
            transport=transport,
            follow_redirects=False,
        )
        self.db = sqlite3.connect(path, timeout=15)
        self.db.execute("""CREATE TABLE IF NOT EXISTS responses(
            url TEXT PRIMARY KEY, etag TEXT, body BLOB NOT NULL, checked REAL NOT NULL,
            ttl INTEGER NOT NULL)""")
        self.budget = Budget(limit)
        self.replay, self.refresh, self.sleep = replay, refresh, sleep
        self.used: set[str] = set()
        self.hits = 0
        self.statuses: list[int] = []
        self.aliases: dict[str, str] = {}
        self.requests: list[str] = []
        self.errors: dict[str, str] = {}

    def close(self) -> None:
        self.db.close()
        self.http.close()

    def get(self, url: str) -> dict[str, Any]:
        if not URL.fullmatch(url):
            raise Gap("Unexpected archive URL")
        if url in self.errors:
            raise Gap(self.errors[url])
        for _ in range(5):
            cached = self.db.execute(
                "SELECT etag,body,checked,ttl FROM responses WHERE url=?", (url,)
            ).fetchone()
            if cached and (
                url in self.used
                or self.replay
                or (not self.refresh and time.time() - cached[2] < cached[3])
            ):
                if self.replay and url not in self.used:
                    self.budget.spend()
                self.hits += 1
                self.used.add(url)
                try:
                    data = json.loads(zlib.decompress(cached[1]))
                except (zlib.error, ValueError) as exc:
                    raise Gap(f"Damaged cached response for {url}") from exc
            elif self.replay:
                raise Exhausted(f"Offline cache ends before {url}")
            else:
                try:
                    data = self._fetch(url, cached)
                except Gap as exc:
                    self.errors[url] = str(exc)
                    raise
                self.used.add(url)
            if not isinstance(data, dict):
                raise Gap(f"Expected a JSON object at {url}")
            if "_redirect" not in data:
                return data
            target = data["_redirect"]
            if (
                not isinstance(target, str)
                or not URL.fullmatch(target)
                or target.split("/")[6:] != url.split("/")[6:]
            ):
                raise Gap("Unsafe or inconsistent player redirect")
            self.aliases[url.split("/")[5]] = target.split("/")[5]
            url = target
        raise Gap("Too many redirects")

    def _fetch(self, url: str, cached: tuple[Any, ...] | None) -> dict[str, Any]:
        headers = {"If-None-Match": cached[0]} if cached and cached[0] else {}
        with _SERIAL:
            for attempt in range(4):
                self.budget.spend()
                self.requests.append(url)
                try:
                    res = self.http.get(url, headers=headers)
                except httpx.HTTPError as exc:
                    if attempt == 3:
                        raise Gap(f"Network failure for {url}: {type(exc).__name__}") from exc
                    self.sleep(2**attempt)
                    continue
                self.statuses.append(res.status_code)
                if res.status_code in (429, 500, 502, 503, 504):
                    wait = retry_delay(res.headers.get("Retry-After", ""), attempt)
                    if attempt == 3 or wait > 60:
                        raise Exhausted(
                            f"Service paused (HTTP {res.status_code}). Retry in at least {wait:.0f}s"
                        )
                    if self.budget.used >= self.budget.limit:
                        raise Exhausted("No budget left to retry")
                    self.sleep(wait)
                    continue
                break
        if res.status_code == 304 and cached:
            self.db.execute("UPDATE responses SET checked=? WHERE url=?", (time.time(), url))
            self.db.commit()
            self.hits += 1
            try:
                return json.loads(zlib.decompress(cached[1]))
            except (ValueError, zlib.error) as exc:
                raise Gap("Damaged cached response") from exc
        if res.status_code in (301, 302, 307, 308) and res.headers.get("location"):
            data = {"_redirect": urljoin(url, res.headers["location"])}
        elif res.status_code == 200:
            try:
                data = res.json()
            except ValueError as exc:
                raise Gap(f"Invalid JSON at {url}") from exc
            if not isinstance(data, dict) or "_redirect" in data:
                raise Gap(f"Unexpected response at {url}")
        else:
            raise Gap(f"HTTP {res.status_code} for {url}. Account or data may be unavailable.")
        ttl = re.search(r"\bmax-age=(\d+)", res.headers.get("cache-control", ""))
        seconds = min(86400, int(ttl[1])) if ttl else 0
        self.db.execute(
            "INSERT OR REPLACE INTO responses VALUES(?,?,?,?,?)",
            (
                url,
                res.headers.get("etag"),
                zlib.compress(json.dumps(data).encode()),
                time.time(),
                seconds,
            ),
        )
        self.db.commit()
        return data
