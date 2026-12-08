import numpy as np
import pandas as pd
import pytest

from scraper import indicators as ind


@pytest.fixture
def prices():
    rng = np.random.default_rng(42)
    return pd.Series(10 + np.cumsum(rng.normal(0, 0.1, 300)))


def test_ema_matches_recursive_definition():
    s = pd.Series([1.0, 2.0, 3.0, 4.0])
    alpha = 2 / (3 + 1)
    expected = [1.0]
    for x in s.iloc[1:]:
        expected.append(alpha * x + (1 - alpha) * expected[-1])
    assert ind.ema(s, 3).tolist() == pytest.approx(expected)


def test_macd_histogram_is_line_minus_signal(prices):
    m = ind.macd(prices)
    assert (m["MACD_Histogram"] - (m["MACD"] - m["MACD_Signal"])).abs().max() < 1e-12
    assert m["MACD"].iloc[0] == 0  # EMA ทั้งสองเริ่มที่ราคาเดียวกัน


def test_rsi_bounds_and_extremes(prices):
    r = ind.rsi(prices)
    assert np.isnan(r.iloc[0])
    assert r.dropna().between(0, 100).all()

    up = pd.Series(np.arange(1, 40, dtype=float))
    assert ind.rsi(up).iloc[-1] == 100

    down = pd.Series(np.arange(40, 1, -1, dtype=float))
    assert ind.rsi(down).iloc[-1] == pytest.approx(0)

    flat = pd.Series([5.0] * 20)
    assert ind.rsi(flat).isna().all()


def test_rsi_matches_wilder_reference():
    s = pd.Series([44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08])
    period = 3
    delta = s.diff().fillna(0)
    ag = al = 0.0
    out = []
    for i, d in enumerate(delta):
        g, l = max(d, 0), max(-d, 0)
        if i == 0:
            ag, al = g, l
        else:
            ag = ag + (g - ag) / period
            al = al + (l - al) / period
        out.append(np.nan if al == 0 and ag == 0 else (100.0 if al == 0 else 100 - 100 / (1 + ag / al)))
    out[0] = np.nan
    np.testing.assert_allclose(ind.rsi(s, period).to_numpy(), np.array(out), equal_nan=True)


def test_stochastic_range_and_flat_prices(prices):
    st = ind.stochastic(prices)
    assert st["%K"].dropna().between(0, 100).all()
    # ราคาไม่ขยับเลย -> หาร 0 -> NaN แทนที่จะ error
    flat = ind.stochastic(pd.Series([3.0] * 10))
    assert flat["%K"].isna().all()


def test_stochastic_at_high_is_100():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    assert ind.stochastic(s, k_period=3)["%K"].iloc[-1] == 100


def test_bollinger_symmetry(prices):
    b = ind.bollinger(prices)
    upper_gap = b["Bollinger_Upper"] - b["Bollinger_Mid"]
    lower_gap = b["Bollinger_Mid"] - b["Bollinger_Lower"]
    assert (upper_gap - lower_gap).abs().max() < 1e-12
    window = prices.iloc[-20:]
    assert b["Bollinger_Mid"].iloc[-1] == pytest.approx(window.mean())
    assert upper_gap.iloc[-1] == pytest.approx(2 * window.std())


@pytest.mark.parametrize(
    "cond, expected",
    [
        ([True, True, False, False, False, np.nan, True], [1, 2, -1, -2, -3, 0, 1]),
        ([False, True, True, True], [-1, 1, 2, 3]),
        ([np.nan, np.nan], [0, 0]),
        ([], []),
    ],
)
def test_streak(cond, expected):
    assert ind.streak(pd.Series(cond, dtype=object)).tolist() == expected


def test_add_indicators_columns_and_no_mutation(prices):
    df = pd.DataFrame({"date": pd.date_range("2024-01-01", periods=len(prices)).astype(str), "value": prices})
    original = df.copy()
    out = ind.add_indicators(df)
    pd.testing.assert_frame_equal(df, original)
    for col in ["EMA20", "EMA200", "MACD", "RSI14", "RSI_Signal", "%K", "%D", "Bollinger_Upper",
                "Above_EMA20_Streak", "Above_EMA200_Streak", "MACD_Bull_Streak", "MACD_Hist_Streak"]:
        assert col in out.columns
    assert len(out) == len(df)
