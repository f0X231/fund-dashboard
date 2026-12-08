"""HTTP client สำหรับ Finnomena API: retry, timeout, rate limit และดึงหลายกองพร้อมกัน"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Iterable

import requests

from . import config

log = logging.getLogger(__name__)


class FetchError(Exception):
    """ดึงข้อมูลไม่สำเร็จ (หลัง retry ครบแล้ว หรือเป็น error ที่ไม่ควร retry)"""


class RateLimiter:
    """บังคับระยะห่างขั้นต่ำระหว่าง request ทุกตัว ใช้ร่วมกันได้หลาย thread"""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._next_at = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            wait_for = self._next_at - now
            self._next_at = max(now, self._next_at) + self.min_interval
        if wait_for > 0:
            time.sleep(wait_for)

    def pause(self, seconds: float) -> None:
        """หยุดทุก thread ชั่วคราว (ใช้ตอนโดน 429)"""
        with self._lock:
            self._next_at = max(self._next_at, time.monotonic() + seconds)


class FinnomenaClient:
    def __init__(
        self,
        base_url: str = config.API_BASE,
        min_interval: float = config.MIN_INTERVAL,
        timeout: float = config.TIMEOUT,
        max_retries: int = config.MAX_RETRIES,
        backoff_base: float = config.BACKOFF_BASE,
        rate_limit_wait: float = config.RATE_LIMIT_WAIT,
        session: requests.Session | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.rate_limit_wait = rate_limit_wait
        self.limiter = RateLimiter(min_interval)
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": config.USER_AGENT, "Accept": "application/json"})
        self.request_count = 0
        self._count_lock = threading.Lock()

    # ------------------------------------------------------------------ core
    def get_json(self, path: str, params: dict | None = None) -> Any:
        url = f"{self.base_url}/{path.lstrip('/')}"
        last_err: str = ""
        for attempt in range(1, self.max_retries + 1):
            self.limiter.wait()
            with self._count_lock:
                self.request_count += 1
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
            except (requests.ConnectionError, requests.Timeout) as e:
                last_err = f"{type(e).__name__}: {e}"
                self._sleep_backoff(attempt)
                continue

            if resp.status_code == 429:
                wait = _retry_after(resp) or self.rate_limit_wait * attempt
                log.warning("429 จาก %s รอ %.0f วินาที", url, wait)
                self.limiter.pause(wait)
                last_err = "HTTP 429 Too Many Requests"
                continue
            if resp.status_code >= 500:
                last_err = f"HTTP {resp.status_code}"
                self._sleep_backoff(attempt)
                continue
            if resp.status_code >= 400:
                # 4xx อื่น ๆ (เช่น 404 ไม่พบกอง) retry ไปก็ไม่หาย
                raise FetchError(f"HTTP {resp.status_code}: {_short(resp.text)}")

            try:
                payload = resp.json()
            except ValueError:
                last_err = f"JSON ไม่ถูกต้อง: {_short(resp.text)}"
                self._sleep_backoff(attempt)
                continue
            return _unwrap(payload)

        raise FetchError(f"ลอง {self.max_retries} ครั้งไม่สำเร็จ ({last_err})")

    def _sleep_backoff(self, attempt: int) -> None:
        if attempt < self.max_retries:
            time.sleep(self.backoff_base * (2 ** (attempt - 1)))

    # ------------------------------------------------------------- endpoints
    def fund_list(self) -> list[dict]:
        data = self.get_json("public/list/")
        if not isinstance(data, list):
            raise FetchError(f"fund list ควรเป็น list แต่ได้ {type(data).__name__}")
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
            raise FetchError("โครงสร้าง NAV ไม่ถูกต้อง (ไม่มี navs)")
        return data["navs"] or []


def _unwrap(payload: Any) -> Any:
    """API v2 ห่อข้อมูลด้วย {status, data}; ถ้า status เป็นเท็จถือว่าล้มเหลว"""
    if isinstance(payload, dict) and "status" in payload:
        if not payload.get("status"):
            msg = payload.get("error_message") or payload.get("message") or "status=false"
            raise FetchError(str(msg))
        return payload.get("data")
    return payload


def _retry_after(resp: requests.Response) -> float | None:
    value = resp.headers.get("Retry-After")
    try:
        return float(value) if value else None
    except ValueError:
        return None


def _short(text: str, n: int = 160) -> str:
    text = " ".join((text or "").split())
    return text[:n]


def fetch_all(
    ids: Iterable[str],
    fn: Callable[[str], Any],
    step: str,
    workers: int = config.WORKERS,
) -> tuple[dict[str, Any], list[dict]]:
    """เรียก fn(fund_id) กับทุกกอง กองที่พลาดจะถูกข้ามและคืนเป็นรายการ error

    คืนค่า (results: {fund_id: data}, errors: [{step, fund_id, error}])
    """
    ids = list(dict.fromkeys(ids))
    results: dict[str, Any] = {}
    errors: list[dict] = []
    total = len(ids)
    if not total:
        return results, errors

    def _one(fid: str):
        return fid, fn(fid)

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(_one, fid): fid for fid in ids}
        for fut in as_completed(futures):
            fid = futures[fut]
            done += 1
            try:
                _, data = fut.result()
                results[fid] = data
            except Exception as e:  # noqa: BLE001 - กองเดียวพลาดต้องไม่ทำให้ทั้งงานล้ม
                errors.append({"step": step, "fund_id": fid, "error": f"{type(e).__name__}: {e}"[:300]})
            if done % 200 == 0 or done == total:
                log.info("[%s] %d/%d (error %d)", step, done, total, len(errors))
    return results, errors
