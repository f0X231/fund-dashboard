// Technical indicators computed in the browser from the NAV series in nav/{fund_id}.json.
//
// Source of truth: scraper/indicators.py (which matches the original notebook). This file ports
// the pandas algorithms it relies on, not just the textbook formulas, so the results match Python
// to within floating-point noise (checked against Python output in indicators.test.ts):
//   - ewm(span | alpha, adjust=False): pandas' recursive kernel, including its NaN handling
//     (ignore_na=False) and the way it derives alpha from the center of mass
//   - rolling(w, min_periods=1).mean / .std (ddof=1): pandas' online add/remove algorithms
//     (Kahan-compensated sum, Welford variance) and its "all values equal" shortcuts
//   - rolling min / max: exact, NaN ignored
// Null NAV values are treated as NaN, as pandas does. Output uses null where Python has NaN.
//
// If you change a formula, change scraper/indicators.py first, then regenerate the fixture:
//   .venv/bin/python -m scripts.make_indicator_fixture

import type { Num } from "../types/data";

export const INDICATOR_KEYS = [
  "EMA20", "EMA50", "EMA90", "EMA200",
  "Bollinger_Upper", "Bollinger_Mid", "Bollinger_Lower",
  "MACD", "MACD_Signal", "MACD_Histogram",
  "RSI14", "RSI_Signal", "%K", "%D",
] as const;
export type IndicatorKey = (typeof INDICATOR_KEYS)[number];
export type Indicators = Record<IndicatorKey, Num[]>;

type Series = Float64Array;

// ---------------------------------------------------------------- ewm
/** pandas: alpha = 1 / (1 + com), with com derived from span or alpha. */
function alphaFromSpan(span: number): number {
  const com = (span - 1) / 2;
  return 1 / (1 + com);
}
function alphaFromAlpha(a: number): number {
  const com = (1 - a) / a;
  return 1 / (1 + com);
}

/** Series.ewm(alpha, adjust=False, ignore_na=False, min_periods=0).mean() */
function ewm(x: Series, alpha: number): Series {
  const n = x.length;
  const out = new Float64Array(n).fill(NaN);
  if (n === 0) return out;
  const oldWtFactor = 1 - alpha;
  const newWt = alpha; // adjust=False
  let weighted = x[0] as number;
  let nobs = weighted === weighted ? 1 : 0;
  out[0] = nobs >= 1 ? weighted : NaN;
  let oldWt = 1;
  for (let i = 1; i < n; i++) {
    const cur = x[i] as number;
    const isObs = cur === cur;
    nobs += isObs ? 1 : 0;
    if (weighted === weighted) {
      // ignore_na=False: the old weight decays on every row, missing or not
      oldWt *= oldWtFactor;
      if (isObs) {
        if (weighted !== cur) {
          weighted = oldWt * weighted + newWt * cur;
          weighted /= oldWt + newWt;
        }
        oldWt = 1; // adjust=False
      }
    } else if (isObs) {
      weighted = cur;
    }
    out[i] = nobs >= 1 ? weighted : NaN;
  }
  return out;
}

const emaSpan = (x: Series, span: number) => ewm(x, alphaFromSpan(span));

// ------------------------------------------------------------ rolling
// Fixed windows [max(0, i - w + 1), i]; min_periods = 1.

/** rolling(w, min_periods=1).mean(): pandas roll_mean */
function rollingMean(x: Series, w: number): Series {
  const n = x.length;
  const out = new Float64Array(n);
  let nobs = 0, sum = 0, negCt = 0, compAdd = 0, compRemove = 0;
  let sameCount = 0, prev = n > 0 ? (x[0] as number) : NaN;
  const add = (val: number) => {
    if (val !== val) return;
    nobs++;
    const y = val - compAdd;
    const t = sum + y;
    compAdd = t - sum - y;
    sum = t;
    if (val < 0 || Object.is(val, -0)) negCt++;
    if (val === prev) sameCount++;
    else sameCount = 1;
    prev = val;
  };
  const remove = (val: number) => {
    if (val !== val) return;
    nobs--;
    const y = -val - compRemove;
    const t = sum + y;
    compRemove = t - sum - y;
    sum = t;
    if (val < 0 || Object.is(val, -0)) negCt--;
  };
  for (let i = 0; i < n; i++) {
    if (i - w >= 0) remove(x[i - w] as number);
    add(x[i] as number);
    let r = NaN;
    if (nobs >= 1) {
      r = sum / nobs;
      if (sameCount >= nobs) r = prev;
      else if (negCt === 0 && r < 0) r = 0;
      else if (negCt === nobs && r > 0) r = 0;
    }
    out[i] = r;
  }
  return out;
}

/** rolling(w, min_periods=1).std() with ddof=1: sqrt of pandas roll_var */
function rollingStd(x: Series, w: number): Series {
  const n = x.length;
  const out = new Float64Array(n);
  const ddof = 1;
  let nobs = 0, mean = 0, ssqdm = 0, compAdd = 0, compRemove = 0;
  let sameCount = 0, prev = n > 0 ? (x[0] as number) : NaN;
  const add = (val: number) => {
    if (val !== val) return;
    if (val === prev) sameCount++;
    else sameCount = 1;
    prev = val;
    nobs++;
    const prevMean = mean - compAdd;
    const y = val - compAdd;
    const t = y - mean;
    compAdd = t + mean - y;
    mean = nobs ? mean + t / nobs : 0;
    ssqdm += (val - prevMean) * (val - mean);
  };
  const remove = (val: number) => {
    if (val !== val) return;
    nobs--;
    if (nobs) {
      const prevMean = mean - compRemove;
      const y = val - compRemove;
      const t = y - mean;
      compRemove = t + mean - y;
      mean -= t / nobs;
      ssqdm -= (val - prevMean) * (val - mean);
    } else {
      mean = 0;
      ssqdm = 0;
    }
  };
  for (let i = 0; i < n; i++) {
    if (i - w >= 0) remove(x[i - w] as number);
    add(x[i] as number);
    let v = NaN;
    if (nobs >= 1 && nobs > ddof) v = nobs === 1 || sameCount >= nobs ? 0 : ssqdm / (nobs - ddof);
    out[i] = v !== v ? NaN : v < 0 ? 0 : Math.sqrt(v); // pandas zsqrt: negative -> 0
  }
  return out;
}

/** rolling(w, min_periods=1).min() / .max(), NaN ignored */
function rollingExtreme(x: Series, w: number, max: boolean): Series {
  const n = x.length;
  const out = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let r = NaN;
    for (let j = Math.max(0, i - w + 1); j <= i; j++) {
      const v = x[j] as number;
      if (v !== v) continue;
      if (r !== r || (max ? v > r : v < r)) r = v;
    }
    out[i] = r;
  }
  return out;
}

// ---------------------------------------------------------- indicators
function rsi(x: Series, period: number): Series {
  const n = x.length;
  const gain = new Float64Array(n);
  const loss = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const d = i === 0 ? NaN : (x[i] as number) - (x[i - 1] as number);
    gain[i] = d > 0 ? d : 0; // delta.where(delta > 0, 0.0): NaN -> 0
    loss[i] = d < 0 ? -d : 0;
  }
  const alpha = alphaFromAlpha(1 / period);
  const avgGain = ewm(gain, alpha);
  const avgLoss = ewm(loss, alpha);
  const out = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const g = avgGain[i] as number;
    const l = avgLoss[i] as number;
    let r = 100 - 100 / (1 + g / l);
    if (!(l !== 0)) r = 100; // where(avg_loss != 0, 100)
    if (g === 0 && l === 0) r = NaN; // flat prices: undefined
    out[i] = i === 0 ? NaN : r;
  }
  return out;
}

function sub(a: Series, b: Series): Series {
  return a.map((v, i) => v - (b[i] as number));
}

/** Compute every indicator for the NAV series (nulls allowed). Arrays align with `values`. */
export function computeIndicators(values: Num[]): Indicators {
  const n = values.length;
  const v = Float64Array.from(values, (x) => (x === null || x === undefined ? NaN : x));

  const ema20 = emaSpan(v, 20), ema50 = emaSpan(v, 50), ema90 = emaSpan(v, 90), ema200 = emaSpan(v, 200);
  const macd = sub(emaSpan(v, 12), emaSpan(v, 26));
  const signal = emaSpan(macd, 9);
  const rsi14 = rsi(v, 14);

  const low = rollingExtreme(v, 14, false);
  const high = rollingExtreme(v, 14, true);
  const k = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const lo = low[i] as number;
    const rng = (high[i] as number) - lo;
    k[i] = rng === 0 ? NaN : (100 * ((v[i] as number) - lo)) / rng; // range 0 -> NaN
  }

  const mid = rollingMean(v, 20);
  const std = rollingStd(v, 20);
  const upper = mid.map((m, i) => m + 2 * (std[i] as number));
  const lower = mid.map((m, i) => m - 2 * (std[i] as number));

  const out = (a: Series): Num[] => Array.from(a, (x) => (Number.isFinite(x) ? x : null));
  return {
    EMA20: out(ema20), EMA50: out(ema50), EMA90: out(ema90), EMA200: out(ema200),
    Bollinger_Upper: out(upper), Bollinger_Mid: out(mid), Bollinger_Lower: out(lower),
    MACD: out(macd), MACD_Signal: out(signal), MACD_Histogram: out(sub(macd, signal)),
    RSI14: out(rsi14), RSI_Signal: out(emaSpan(rsi14, 5)),
    "%K": out(k), "%D": out(rollingMean(k, 3)),
  };
}
