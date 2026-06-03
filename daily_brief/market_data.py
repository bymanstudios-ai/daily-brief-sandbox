"""
Fetches live OHLCV data and computes technical indicators for all instruments.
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
    """
    Return EMA/RSI/MACD/ATR and swing S/R for three timeframes: 1D, 4H, 1H.
    Falls back gracefully when pandas_ta is unavailable.
    """
    try:
        import pandas_ta as ta
        _has_ta = True
    except ImportError:
        logger.warning("pandas_ta not installed — skipping indicator calculation")
        _has_ta = False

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

            row = {"close": latest, "period_high": _safe(high.tail(20).max()),
                   "period_low": _safe(low.tail(20).min())}

            if _has_ta:
                ema20  = ta.ema(close, length=20)
                ema50  = ta.ema(close, length=50)
                ema200 = ta.ema(close, length=min(200, len(df) - 1))
                rsi    = ta.rsi(close, length=14)
                atr    = ta.atr(high, low, close, length=14)
                macd_df = ta.macd(close)

                row.update({
                    "ema20":  _safe(ema20.iloc[-1])  if ema20  is not None else None,
                    "ema50":  _safe(ema50.iloc[-1])  if ema50  is not None else None,
                    "ema200": _safe(ema200.iloc[-1]) if ema200 is not None else None,
                    "rsi":    _safe(rsi.iloc[-1])    if rsi    is not None else None,
                    "atr":    _safe(atr.iloc[-1])    if atr    is not None else None,
                })

                if macd_df is not None and not macd_df.empty:
                    cols = macd_df.columns.tolist()
                    row["macd"]        = _safe(macd_df[cols[0]].iloc[-1]) if len(cols) > 0 else None
                    row["macd_signal"] = _safe(macd_df[cols[1]].iloc[-1]) if len(cols) > 1 else None
                    row["macd_hist"]   = _safe(macd_df[cols[2]].iloc[-1]) if len(cols) > 2 else None

                # Trend
                e20  = row.get("ema20")
                e50  = row.get("ema50")
                e200 = row.get("ema200")
                flags = [latest > e for e in [e20, e50, e200] if e]
                if all(flags):
                    row["trend"] = "Bullish"
                elif not any(flags):
                    row["trend"] = "Bearish"
                else:
                    row["trend"] = "Mixed/Ranging"
            else:
                row["trend"] = "Unknown (pandas_ta missing)"

            # Swing S/R
            swing_highs, swing_lows = _swing_levels(high, low)
            row["resistance"] = sorted([h for h in swing_highs if h and h > latest])[:4]
            row["support"]    = sorted([l for l in swing_lows  if l and l < latest], reverse=True)[:4]

            # Volume ratio
            if not volume.empty and volume.tail(20).mean() > 0:
                row["volume_ratio"] = round(float(volume.iloc[-1]) / float(volume.tail(20).mean()), 2)

            result[tf] = row

        except Exception as exc:
            logger.warning("Technicals failed %s %s: %s", symbol, tf, exc)
            result[tf] = {"error": str(exc)}

    return result
