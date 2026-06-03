"""
Fetches live OHLCV data and computes technical indicators for all instruments.
Indicators are implemented with pure pandas — no pandas_ta dependency needed.
"""

import logging
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

SYMBOLS = {
    "EURUSD": "EURUSD=X",
    "XAUUSD": "GC=F",
    "DXY":    "DX-Y.NYB",
    "SP500":  "^GSPC",
    "VIX":    "^VIX",
    "CRUDE":  "CL=F",
    "SILVER": "SI=F",
    "US10Y":  "^TNX",
    "US2Y":   "^IRX",
}


def _safe(val, decimals=5):
    """Return rounded float or None."""
    try:
        f = float(val)
        return None if pd.isna(f) else round(f, decimals)
    except Exception:
        return None


# ── indicator implementations ─────────────────────────────────────────────────

def _ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False).mean()


def _rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gain  = delta.clip(lower=0).ewm(alpha=1 / length, adjust=False).mean()
    loss  = (-delta.clip(upper=0)).ewm(alpha=1 / length, adjust=False).mean()
    rs    = gain / loss.replace(0, float("nan"))
    return 100 - (100 / (1 + rs))


def _macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
          ) -> tuple[pd.Series, pd.Series, pd.Series]:
    macd_line   = _ema(series, fast) - _ema(series, slow)
    signal_line = _ema(macd_line, signal)
    histogram   = macd_line - signal_line
    return macd_line, signal_line, histogram


def _atr(high: pd.Series, low: pd.Series, close: pd.Series, length: int = 14
         ) -> pd.Series:
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low  - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / length, adjust=False).mean()


# ── helpers ───────────────────────────────────────────────────────────────────

def get_market_snapshot() -> dict:
    """Return latest price snapshot for all tracked instruments."""
    snapshot = {}
    for name, symbol in SYMBOLS.items():
        try:
            hist = yf.Ticker(symbol).history(period="5d", interval="1d")
            if hist.empty:
                snapshot[name] = {"error": "no data"}
                continue

            cur  = _safe(hist["Close"].iloc[-1])
            prev = _safe(hist["Close"].iloc[-2]) if len(hist) > 1 else cur
            chg  = round(cur - prev, 6) if cur and prev else None
            chg_pct = round((chg / prev) * 100, 3) if chg and prev else None

            snapshot[name] = {
                "price":      cur,
                "prev_close": prev,
                "change":     chg,
                "change_pct": chg_pct,
                "high_5d":    _safe(hist["High"].max()),
                "low_5d":     _safe(hist["Low"].min()),
                "symbol":     symbol,
            }
        except Exception as exc:
            logger.warning("Snapshot failed %s (%s): %s", name, symbol, exc)
            snapshot[name] = {"error": str(exc)}
    return snapshot


def _swing_levels(high: pd.Series, low: pd.Series, n: int = 50):
    """Simple swing high/low detection over last n bars."""
    highs, lows = [], []
    h = high.tail(n)
    l = low.tail(n)
    for i in range(2, len(h) - 2):
        hv = h.iloc[i]
        if hv > h.iloc[i-1] and hv > h.iloc[i-2] and hv > h.iloc[i+1] and hv > h.iloc[i+2]:
            highs.append(_safe(hv))
        lv = l.iloc[i]
        if lv < l.iloc[i-1] and lv < l.iloc[i-2] and lv < l.iloc[i+1] and lv < l.iloc[i+2]:
            lows.append(_safe(lv))
    return highs, lows


def get_technical_data(symbol: str, name: str) -> dict:
    """Return EMA/RSI/MACD/ATR and swing S/R for three timeframes: 1D, 4H, 1H."""
    timeframes = {
        "1D": {"period": "365d", "interval": "1d"},
        "4H": {"period":  "60d", "interval": "4h"},
        "1H": {"period":  "14d", "interval": "1h"},
    }

    result = {}
    for tf, params in timeframes.items():
        try:
            df = yf.Ticker(symbol).history(period=params["period"], interval=params["interval"])
            if df.empty or len(df) < 50:
                result[tf] = {"error": "insufficient data"}
                continue

            close  = df["Close"]
            high   = df["High"]
            low    = df["Low"]
            volume = df["Volume"]

            latest = _safe(close.iloc[-1])
            n_bars = len(df)

            row = {
                "close":       latest,
                "period_high": _safe(high.tail(20).max()),
                "period_low":  _safe(low.tail(20).min()),
            }

            ema20_s  = _ema(close, 20)
            ema50_s  = _ema(close, 50)
            ema200_s = _ema(close, min(200, n_bars - 1))
            rsi_s    = _rsi(close, 14)
            atr_s    = _atr(high, low, close, 14)
            macd_l, macd_sig, macd_hist = _macd(close)

            e20  = _safe(ema20_s.iloc[-1])
            e50  = _safe(ema50_s.iloc[-1])
            e200 = _safe(ema200_s.iloc[-1])

            row.update({
                "ema20":       e20,
                "ema50":       e50,
                "ema200":      e200,
                "rsi":         _safe(rsi_s.iloc[-1]),
                "atr":         _safe(atr_s.iloc[-1]),
                "macd":        _safe(macd_l.iloc[-1]),
                "macd_signal": _safe(macd_sig.iloc[-1]),
                "macd_hist":   _safe(macd_hist.iloc[-1]),
            })

            flags = [latest > e for e in [e20, e50, e200] if e is not None]
            if flags and all(flags):
                row["trend"] = "Bullish"
            elif flags and not any(flags):
                row["trend"] = "Bearish"
            else:
                row["trend"] = "Mixed/Ranging"

            swing_highs, swing_lows = _swing_levels(high, low)
            row["resistance"] = sorted([h for h in swing_highs if h and h > latest])[:4]
            row["support"]    = sorted([l for l in swing_lows  if l and l < latest], reverse=True)[:4]

            vol_mean = float(volume.tail(20).mean())
            if vol_mean > 0:
                row["volume_ratio"] = round(float(volume.iloc[-1]) / vol_mean, 2)

            result[tf] = row

        except Exception as exc:
            logger.warning("Technicals failed %s %s: %s", symbol, tf, exc)
            result[tf] = {"error": str(exc)}

    return result
