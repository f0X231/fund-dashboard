"""HTTP client for the Finnomena API that is deliberately slow and polite.

- One request at a time (no threads), one ``requests.Session`` per run.
- A random gap between requests (FINNOMENA_MIN_DELAY..FINNOMENA_MAX_DELAY seconds) and a longer
  random pause after every FINNOMENA_BATCH_SIZE requests.
- 429 / 5xx / network errors are retried with exponential backoff plus jitter (at most
  FINNOMENA_MAX_RETRIES retries); a ``Retry-After`` header is honoured.
- Several 429 responses in a row raise ``RateLimitedError`` so the caller stops the run and
  resumes from the same fund next time. Running past the time budget raises ``BudgetExceeded``.
- An honest User-Agent that names this project; no browser impersonation, no header or proxy rotation.

Time, sleeping and randomness are injectable so tests run instantly.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable

import requests

from . import config

log = logging.getLogger(__name__)


# ------------------------------------------------------------------ errors
class FetchError(Exception):
    """One request failed for good (after retries, or a non-retryable 4xx). Skip that fund."""


class StopRun(Exception):
    """Stop the whole run now; the next run resumes from the current fund."""

    reason = "stopped"


class RateLimitedError(StopRun):
    reason = "rate_limited"


class BudgetExceeded(StopRun):
    reason = "time_budget"


# ------------------------------------------------------------------ settings
@dataclass(frozen=True)
class PoliteSettings:
    min_delay: float = 1.5
    max_delay: float = 4.0
    batch_size: int = 50
    batch_pause_min: float = 30.0
    batch_pause_max: float = 90.0
    timeout: float = 30.0
    max_retries: int = 5
    backoff_base: float = 5.0          # 5xx / network: ~5, 10, 20, 40, 80 s (+ jitter)
    backoff_base_429: float = 30.0     # 429 without Retry-After: ~30, 60, 120 s (+ jitter)
    backoff_cap: float = 300.0
    max_retry_after: float = 900.0     # a longer Retry-After stops the run instead of waiting
    max_consecutive_429: int = 3

    @classmethod
    def from_env(cls) -> "PoliteSettings":
        e = config.env_float
        s = cls(
            min_delay=e("FINNOMENA_MIN_DELAY", cls.min_delay),
            max_delay=e("FINNOMENA_MAX_DELAY", cls.max_delay),
            batch_size=int(e("FINNOMENA_BATCH_SIZE", cls.batch_size)),
            batch_pause_min=e("FINNOMENA_BATCH_PAUSE_MIN", cls.batch_pause_min),
            batch_pause_max=e("FINNOMENA_BATCH_PAUSE_MAX", cls.batch_pause_max),
            timeout=e("FINNOMENA_TIMEOUT", cls.timeout),
            max_retries=int(e("FINNOMENA_MAX_RETRIES", cls.max_retries)),
            backoff_base=e("FINNOMENA_BACKOFF_BASE", cls.backoff_base),
            backoff_base_429=e("FINNOMENA_BACKOFF_BASE_429", cls.backoff_base_429),
            backoff_cap=e("FINNOMENA_BACKOFF_CAP", cls.backoff_cap),
            max_retry_after=e("FINNOMENA_MAX_RETRY_AFTER", cls.max_retry_after),
            max_consecutive_429=int(e("FINNOMENA_MAX_CONSECUTIVE_429", cls.max_consecutive_429)),
        )
        return s.normalized()

    def normalized(self) -> "PoliteSettings":
        lo, hi = sorted((max(0.0, self.min_delay), max(0.0, self.max_delay)))
        plo, phi = sorted((max(0.0, self.batch_pause_min), max(0.0, self.batch_pause_max)))
        return PoliteSettings(
            min_delay=lo, max_delay=hi,
            batch_size=max(1, self.batch_size),
            batch_pause_min=plo, batch_pause_max=phi,
            timeout=max(1.0, self.timeout),
            max_retries=max(0, self.max_retries),
            backoff_base=max(0.0, self.backoff_base),
            backoff_base_429=max(0.0, self.backoff_base_429),
            backoff_cap=max(0.0, self.backoff_cap),
            max_retry_after=max(0.0, self.max_retry_after),
            max_consecutive_429=max(1, self.max_consecutive_429),
        )


@dataclass
class Stats:
    requests: int = 0
    http_429: int = 0
    http_5xx: int = 0
    network_errors: int = 0
    retries: int = 0
    long_pauses: int = 0
    sleep_sec: float = 0.0

    def as_dict(self) -> dict:
        d = dict(self.__dict__)
        d["sleep_sec"] = round(self.sleep_sec)
        return d

    def minus(self, other: "Stats") -> dict:
        return {k: (round(v - getattr(other, k)) if isinstance(v, float) else v - getattr(other, k))
                for k, v in self.__dict__.items()}

    def copy(self) -> "Stats":
        return Stats(**self.__dict__)


# ------------------------------------------------------------------ throttle
@dataclass
class Throttle:
    """Spaces requests out and enforces the run's deadline. Not thread-safe on purpose."""

    settings: PoliteSettings
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    rng: random.Random = field(default_factory=random.Random)
    deadline: float | None = None
    stats: Stats = field(default_factory=Stats)
    _last_end: float | None = None

    def before_request(self) -> None:
        s = self.settings
        if self.stats.requests > 0:
            if self.stats.requests % s.batch_size == 0:
                self.stats.long_pauses += 1
                self.wait(self.rng.uniform(s.batch_pause_min, s.batch_pause_max))
            else:
                gap = self.rng.uniform(s.min_delay, s.max_delay)
                elapsed = self.clock() - self._last_end if self._last_end is not None else 0.0
                self.wait(gap - elapsed)
        self.check_deadline()
        self.stats.requests += 1

    def after_request(self) -> None:
        self._last_end = self.clock()

    def wait(self, seconds: float) -> None:
        if seconds <= 0:
            return
        if self.deadline is not None and self.clock() + seconds > self.deadline:
            raise BudgetExceeded(f"waiting {seconds:.0f}s would pass the time budget")
        self.sleep(seconds)
        self.stats.sleep_sec += seconds

    def check_deadline(self) -> None:
        if self.deadline is not None and self.clock() >= self.deadline:
            raise BudgetExceeded("time budget used up")

    def remaining(self) -> float | None:
        return None if self.deadline is None else self.deadline - self.clock()

    def backoff(self, attempt: int, base: float) -> float:
        """Exponential backoff with "equal jitter": half fixed, half random. attempt starts at 0."""
        exp = min(self.settings.backoff_cap, base * (2 ** attempt))
        return exp / 2 + self.rng.uniform(0, exp / 2)


# ------------------------------------------------------------------ client
class FinnomenaClient:
    def __init__(
        self,
        base_url: str = config.API_BASE,
        settings: PoliteSettings | None = None,
        session: requests.Session | None = None,
        throttle: Throttle | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ):
        self.base_url = base_url.rstrip("/")
        self.settings = settings or PoliteSettings.from_env()
        self.throttle = throttle or Throttle(self.settings)
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": config.USER_AGENT, "Accept": "application/json"})
        self.now = now
        self.consecutive_429 = 0

    @property
    def stats(self) -> Stats:
        return self.throttle.stats

    def get_json(self, path: str, params: dict | None = None) -> Any:
        s, t = self.settings, self.throttle
        url = f"{self.base_url}/{path.lstrip('/')}"
        last_err = ""
        for attempt in range(s.max_retries + 1):
            t.before_request()
            try:
                resp = self.session.get(url, params=params, timeout=s.timeout)
            except (requests.ConnectionError, requests.Timeout) as e:
                t.after_request()
                t.stats.network_errors += 1
                last_err = f"{type(e).__name__}: {e}"
                if attempt < s.max_retries:
                    t.stats.retries += 1
                    t.wait(t.backoff(attempt, s.backoff_base))
                continue
            t.after_request()

            if resp.status_code == 429:
                t.stats.http_429 += 1
                self.consecutive_429 += 1
                retry_after = parse_retry_after(resp.headers.get("Retry-After"), self.now())
                if self.consecutive_429 >= s.max_consecutive_429:
                    raise RateLimitedError(f"HTTP 429 {self.consecutive_429} times in a row ({url})")
                if retry_after is not None and retry_after > s.max_retry_after:
                    raise RateLimitedError(f"Retry-After {retry_after:.0f}s is longer than allowed")
                last_err = "HTTP 429 Too Many Requests"
                if attempt < s.max_retries:
                    wait = retry_after if retry_after is not None else t.backoff(attempt, s.backoff_base_429)
                    log.warning("429 from %s, waiting %.0fs", url, wait)
                    t.stats.retries += 1
                    t.wait(wait)
                continue

            self.consecutive_429 = 0
            if resp.status_code >= 500:
                t.stats.http_5xx += 1
                last_err = f"HTTP {resp.status_code}"
                if attempt < s.max_retries:
                    retry_after = parse_retry_after(resp.headers.get("Retry-After"), self.now())
                    wait = retry_after if retry_after is not None else t.backoff(attempt, s.backoff_base)
                    t.stats.retries += 1
                    t.wait(min(wait, s.max_retry_after))
                continue
            if resp.status_code >= 400:
                # other 4xx (e.g. 404 unknown fund) will not fix itself
                raise FetchError(f"HTTP {resp.status_code}: {_short(resp.text)}")

            try:
                payload = resp.json()
            except ValueError:
                raise FetchError(f"invalid JSON: {_short(resp.text)}") from None
            return _unwrap(payload)

        raise FetchError(f"gave up after {s.max_retries} retries ({last_err})")

    # ------------------------------------------------------------- endpoints
    def fund_list(self) -> list[dict]:
        data = self.get_json("public/list/")
        if not isinstance(data, list):
            raise FetchError(f"fund list should be a list, got {type(data).__name__}")
        return data

    def fund_overview(self, fund_id: str) -> dict:
        return self.get_json(f"v2/public/funds/{fund_id}")

    def fund_performance(self, fund_id: str) -> dict:
        return self.get_json(f"v2/public/funds/{fund_id}/performance")

    def fund_portfolio(self, fund_id: str) -> dict:
        return self.get_json(f"v2/public/funds/{fund_id}/portfolio")

    def fund_fee(self, fund_id: str) -> dict:
        return self.get_json(f"v2/public/funds/{fund_id}/fee")

    def fund_nav(self, fund_id: str, range_: str = "MAX") -> list[dict]:
        data = self.get_json(f"v2/public/funds/{fund_id}/nav/q", params={"range": range_})
        if not isinstance(data, dict) or "navs" not in data:
            raise FetchError("unexpected NAV payload (no navs)")
        return data["navs"] or []


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Retry-After is either delay-seconds or an HTTP date. Returns seconds (>= 0) or None."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - now).total_seconds())


def _unwrap(payload: Any) -> Any:
    """v2 responses are wrapped in {status, data}; status false means failure."""
    if isinstance(payload, dict) and "status" in payload:
        if not payload.get("status"):
            msg = payload.get("error_message") or payload.get("message") or "status=false"
            raise FetchError(str(msg))
        return payload.get("data")
    return payload


def _short(text: str, n: int = 160) -> str:
    return " ".join((text or "").split())[:n]
