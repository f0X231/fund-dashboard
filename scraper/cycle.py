"""Resume state for long jobs that are split across several runs.

A *cycle* is one pass over every fund for a job (daily or weekly). A run processes funds in
fund_id order until it finishes, runs out of time, or is rate limited; the state saved in
``last_run.json -> resume.<job>`` lets the next run continue from the fund where it stopped.

State shape::

    {"cycle_started_at": "2026-12-08T15:00:03+00:00", "next_fund_id": "F00000ABCD" | None,
     "done": 1234, "total": 3322, "completed_at": "..." | None, "last_stop_reason": "time_budget" | None}
"""

from __future__ import annotations

from datetime import datetime, timedelta


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def plan(all_ids: list[str], state: dict | None, now: datetime, min_gap_hours: float) -> tuple[list[str], dict]:
    """Return (fund ids to process in order, state for this run).

    - A cycle in progress continues from ``next_fund_id``.
    - A cycle completed less than ``min_gap_hours`` ago yields an empty list (nothing to do).
    - Otherwise a new cycle starts over all ids.
    """
    ids = sorted(dict.fromkeys(all_ids))
    state = dict(state or {})
    nxt = state.get("next_fund_id")
    if nxt:
        state["total"] = state.get("done", 0) + sum(1 for i in ids if i >= nxt)
        return [i for i in ids if i >= nxt], state

    completed = _parse(state.get("completed_at"))
    if completed is not None and now - completed < timedelta(hours=min_gap_hours):
        return [], state

    return ids, {
        "cycle_started_at": _iso(now),
        "next_fund_id": None,
        "done": 0,
        "total": len(ids),
        "completed_at": None,
        "last_stop_reason": None,
    }


def advance(state: dict, processed: int, remaining: list[str], stop_reason: str | None, now: datetime) -> dict:
    """State after a run that processed ``processed`` funds and left ``remaining`` undone."""
    state = dict(state)
    state["done"] = state.get("done", 0) + processed
    if remaining:
        state["next_fund_id"] = remaining[0]
        state["last_stop_reason"] = stop_reason
        state["completed_at"] = None
    else:
        state["next_fund_id"] = None
        state["last_stop_reason"] = None
        state["completed_at"] = _iso(now)
    return state
