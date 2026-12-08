"""อ่าน/เขียนไฟล์ข้อมูลแบบ deterministic เพื่อให้ git diff ว่างเมื่อข้อมูลไม่เปลี่ยน"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

NAV_COLUMNS = ["date", "value", "amount"]


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_if_changed(path: Path, text: str) -> bool:
    """เขียนไฟล์เฉพาะเมื่อเนื้อหาเปลี่ยน คืน True ถ้ามีการเขียน"""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    atomic_write_text(path, text)
    return True


# ------------------------------------------------------------------ JSONL raw
def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, records: Iterable[dict], key: str = "fund_id") -> bool:
    rows = sorted(records, key=lambda r: str(r.get(key, "")))
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    return write_if_changed(path, text)


def merge_records(
    old: list[dict],
    new: dict[str, dict],
    keep_ids: Iterable[str] | None = None,
    key: str = "fund_id",
) -> list[dict]:
    """รวมผลรอบนี้กับของเดิม: กองที่ดึงสำเร็จใช้ของใหม่ กองที่พลาดใช้ของเดิมไว้ก่อน

    keep_ids: ถ้ากำหนด จะเก็บเฉพาะกองที่อยู่ในรายการนี้ (ตัดกองที่หายไปจาก list แล้ว)
    """
    merged = {str(r.get(key)): r for r in old if r.get(key)}
    for fid, rec in new.items():
        if rec:
            rec = dict(rec)
            rec.setdefault(key, fid)
            merged[fid] = rec
    if keep_ids is not None:
        keep = set(keep_ids)
        merged = {k: v for k, v in merged.items() if k in keep}
    return list(merged.values())


# ------------------------------------------------------------------ NAV CSV
def read_nav(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=NAV_COLUMNS)
    df = pd.read_csv(path, dtype={"date": str})
    for col in NAV_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA
    return df[NAV_COLUMNS]


def write_nav(path: Path, df: pd.DataFrame) -> bool:
    df = df[NAV_COLUMNS].sort_values("date").drop_duplicates("date", keep="last")
    text = df.to_csv(index=False, lineterminator="\n", float_format="%.10g")
    return write_if_changed(path, text)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any, compact: bool = False) -> bool:
    if compact:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    return write_if_changed(path, text)
