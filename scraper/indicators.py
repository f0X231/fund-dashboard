"""Technical indicators จาก NAV รายวัน (พอร์ตจาก notebook เดิม)

กองทุนมีแค่ราคาปิด (NAV) ไม่มี high/low ดังนั้น Stochastic ใช้ค่า NAV แทน high/low
(pseudo stochastic) เหมือนใน notebook
"""

from __future__ import annotations

import numpy as np
import pandas as pd

EMA_SPANS = (20, 50, 90, 200)


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(series, fast) - ema(series, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"MACD": line, "MACD_Signal": sig, "MACD_Histogram": line - sig}, index=series.index)


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """RSI แบบ Wilder (EMA alpha = 1/period) ถ้าไม่มีขาลงเลย RSI = 100"""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = avg_gain / avg_loss
        out = 100 - 100 / (1 + rs)
    out = out.where(avg_loss != 0, 100.0)
    out = out.where(~((avg_gain == 0) & (avg_loss == 0)), np.nan)  # ราคานิ่งสนิท ไม่มีความหมาย
    out.iloc[:1] = np.nan
    return out


def stochastic(series: pd.Series, k_period: int = 14, d_period: int = 3) -> pd.DataFrame:
    low = series.rolling(k_period, min_periods=1).min()
    high = series.rolling(k_period, min_periods=1).max()
    rng = (high - low).replace(0, np.nan)
    k = 100 * (series - low) / rng
    d = k.rolling(d_period, min_periods=1).mean()
    return pd.DataFrame({"%K": k, "%D": d}, index=series.index)


def bollinger(series: pd.Series, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    mid = series.rolling(window, min_periods=1).mean()
    std = series.rolling(window, min_periods=1).std()
    return pd.DataFrame(
        {"Bollinger_Mid": mid, "Bollinger_Upper": mid + num_std * std, "Bollinger_Lower": mid - num_std * std},
        index=series.index,
    )


def streak(condition: pd.Series) -> pd.Series:
    """นับวันต่อเนื่อง: บวกเมื่อเงื่อนไขจริงติดกัน, ลบเมื่อเท็จติดกัน, 0 เมื่อเป็นค่าว่าง

    เช่น [T, T, F, F, F, NaN, T] -> [1, 2, -1, -2, -3, 0, 1]
    """
    valid = condition.notna()
    cond = condition.where(valid, False).astype(bool)
    sign = np.where(valid, np.where(cond, 1, -1), 0)
    sign = pd.Series(sign, index=condition.index)
    group = (sign != sign.shift()).cumsum()
    counts = sign.groupby(group).cumcount() + 1
    return (counts * sign).astype(int)


def _above(a: pd.Series, b: pd.Series) -> pd.Series:
    cond = (a > b).astype(object)
    cond[a.isna() | b.isna()] = np.nan
    return cond


def add_indicators(df: pd.DataFrame, value_col: str = "value") -> pd.DataFrame:
    """คืน DataFrame ใหม่ที่มีคอลัมน์ indicator ทั้งหมด (ต้องเรียงตามวันที่ก่อน)"""
    out = df.copy()
    v = pd.to_numeric(out[value_col], errors="coerce")
    for span in EMA_SPANS:
        out[f"EMA{span}"] = ema(v, span)
    out = out.join(macd(v))
    out["RSI14"] = rsi(v, 14)
    out["RSI_Signal"] = ema(out["RSI14"], 5)
    out = out.join(stochastic(v))
    out = out.join(bollinger(v))
    for span in EMA_SPANS:
        out[f"Above_EMA{span}_Streak"] = streak(_above(v, out[f"EMA{span}"]))
    out["MACD_Bull_Streak"] = streak(_above(out["MACD"], out["MACD_Signal"]))
    out["MACD_Hist_Streak"] = streak(_above(out["MACD_Histogram"], pd.Series(0.0, index=out.index)))
    return out
