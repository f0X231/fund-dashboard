"""Test doubles: fake time and fake HTTP, so client tests run instantly and offline."""

from __future__ import annotations

import random
from datetime import datetime, timezone

import requests

from scraper.client import FinnomenaClient, PoliteSettings, Throttle


class FakeTime:
    """A clock that only moves when something sleeps (or a request takes time)."""

    def __init__(self, start: float = 1000.0):
        self.t = start
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.t += seconds

    def advance(self, seconds: float) -> None:
        self.t += seconds


class FakeResponse:
    def __init__(self, status: int = 200, payload=None, headers: dict | None = None):
        self.status_code = status
        self._payload = payload if payload is not None else {"status": True, "data": {}}
        self.headers = headers or {}
        self.text = str(self._payload)

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeSession:
    """Returns queued responses in order, or asks ``router(url, params)`` when the queue is empty."""

    def __init__(self, responses=None, router=None, time: FakeTime | None = None, latency: float = 0.0):
        self.responses = list(responses or [])
        self.router = router
        self.headers: dict = {}
        self.calls: list[tuple[str, dict | None]] = []
        self.call_times: list[float] = []
        self.time = time
        self.latency = latency

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.time is not None:
            self.call_times.append(self.time.t)
        if self.time is not None and self.latency:
            self.time.advance(self.latency)
        r = self.responses.pop(0) if self.responses else self.router(url, params)
        if isinstance(r, Exception):
            raise r
        return r


NOW = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)


def make_client(responses=None, router=None, seed: int = 1, deadline: float | None = None,
                latency: float = 0.0, **settings) -> tuple[FinnomenaClient, FakeSession, FakeTime]:
    ft = FakeTime()
    s = PoliteSettings(**settings).normalized()
    throttle = Throttle(s, clock=ft.clock, sleep=ft.sleep, rng=random.Random(seed))
    if deadline is not None:
        throttle.deadline = ft.clock() + deadline
    session = FakeSession(responses, router, time=ft, latency=latency)
    client = FinnomenaClient(settings=s, session=session, throttle=throttle, now=lambda: NOW)
    return client, session, ft


OK = FakeResponse(200, {"status": True, "data": {"x": 1}})
TIMEOUT = requests.Timeout("slow")
