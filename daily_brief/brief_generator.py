"""
Generates the full 9-section daily brief using the Claude API (claude-opus-4-8).
Market data and calendar events are injected into the prompt so Claude can
ground its analysis in live numbers.
"""

import logging
import os
from datetime import datetime, timezone

import anthropic

logger = logging.getLogger(__name__)


# ── formatters ────────────────────────────────────────────────────────────────

def _fmt_snapshot(snapshot: dict) -> str:
    rows = []
    for name, d in snapshot.items():
        if "error" in d:
            rows.append(f"  {name}: unavailable ({d['error']})")
            continue
        sign = "+" if (d.get("change") or 0) >= 0 else ""
        rows.append(
            f"  {name:<8} {d['price']:.5f} | "
            f"chg {sign}{d['change']:.5f} ({sign}{d['change_pct']:.2f}%) | "
            f"5d range {d['low_5d']:.5f}–{d['high_5d']:.5f}"
        )
    return "\n".join(rows)


def _fmt_tech(tech: dict, pair: str) -> str:
    lines = [f"{pair} Technicals:"]
    for tf, d in tech.items():
        if "error" in d:
            lines.append(f"  [{tf}] {d['error']}")
            continue
        lines += [
            f"  [{tf}]",
            f"    Close:       {d.get('close')}",
            f"    Trend:       {d.get('trend')}",
            f"    EMA20/50/200: {d.get('ema20')} / {d.get('ema50')} / {d.get('ema200')}",
            f"    RSI(14):     {d.get('rsi')}",
            f"    MACD / Signal / Hist: {d.get('macd')} / {d.get('macd_signal')} / {d.get('macd_hist')}",
            f"    ATR(14):     {d.get('atr')}",
            f"    20-bar range: {d.get('period_low')} – {d.get('period_high')}",
            f"    Resistance:  {d.get('resistance', [])}",
            f"    Support:     {d.get('support', [])}",
            f"    Volume ratio vs 20-bar avg: {d.get('volume_ratio')}",
        ]
    return "\n".join(lines)


def _fmt_calendar(events: list[dict]) -> str:
    if not events:
        return "  No HIGH/MEDIUM impact events found in the next 48 hours."
    rows = []
    for e in events:
        actual = f" | Actual: {e['actual']}" if e.get("actual") else ""
        rows.append(
            f"  [{e['time_et']} ET / add 6h for CET] {e['country']} — {e['title']}"
            f" | {e['impact']} | Fcst: {e['forecast']} | Prev: {e['previous']}{actual}"
        )
    return "\n".join(rows)


# ── prompt ────────────────────────────────────────────────────────────────────

_SYSTEM = """\
You are a senior institutional forex and commodities analyst with 15+ years of \
experience covering EUR/USD and XAU/USD. You combine rigorous macro-fundamental \
analysis with advanced technical analysis (ICT/Smart Money Concepts: liquidity \
sweeps, order blocks, FVGs, BOS/CHoCH, premium/discount arrays). Your briefs \
are used by professional prop traders before the European open. Be precise with \
price levels, probability estimates, and risk parameters. Avoid vague language.\
"""


def _build_prompt(snapshot, eurusd_tech, xauusd_tech, calendar, today_str, utc_str) -> str:
    return f"""\
Generate a comprehensive professional daily trading brief for **{today_str}** ({utc_str}).

=== LIVE MARKET DATA ===
{_fmt_snapshot(snapshot)}

=== EUR/USD TECHNICALS (live) ===
{_fmt_tech(eurusd_tech, "EUR/USD")}

=== XAU/USD TECHNICALS (live) ===
{_fmt_tech(xauusd_tech, "XAU/USD")}

=== ECONOMIC CALENDAR — NEXT 48 h (HIGH/MEDIUM impact) ===
{_fmt_calendar(calendar)}

---

Using the live data above plus your current macro and market knowledge, produce \
the full brief below. Fill EVERY field with specific numbers and levels — never \
write "TBD" or leave a table cell empty.

---

# 📊 DAILY TRADING BRIEF — {today_str}

## 1. SUMMARY
- **Market Sentiment:** [Risk-On / Risk-Off / Neutral] — 1-sentence rationale
- **USD Outlook:** [Bullish / Bearish / Neutral] — 1-sentence rationale
- **Confidence Level:** [1–10] — why
- **Key Catalyst:** [single most important driver today]

---

## 2. MACRO OVERVIEW

### 🇺🇸 United States
- **Fed Outlook & Rate Path:** current stance, next meeting expectations, dot-plot context
- **Inflation:** latest CPI/PCE readings, trend and Fed implications
- **Labour Market:** NFP, unemployment rate, wage growth trend
- **GDP & Growth:** latest print, trajectory
- **Treasury Yields:** 10Y and 2Y current levels, curve shape, recent move
- **EUR/USD impact:** [specific directional statement]
- **XAU/USD impact:** [specific directional statement]

### 🇪🇺 Eurozone
- **ECB Outlook & Rate Path:** current stance, forward guidance, next meeting
- **Inflation:** latest HICP, core, trend
- **Growth:** GDP, PMI composite, divergence vs. US
- **Geopolitical/Political risks:** energy, trade, politics
- **EUR/USD impact:** [specific directional statement]

### 🥇 Gold (XAU/USD)
- **Real Yield Dynamic:** US 10Y TIPS yield, direction, gold correlation
- **Safe-Haven Demand:** geopolitical drivers, flight-to-safety flows
- **Central Bank Buying:** recent trends, headline buyers
- **DXY Correlation:** strength of inverse relationship today
- **XAU/USD impact:** [specific directional statement]

---

## 3. SENTIMENT ANALYSIS

### Institutional & COT Positioning
- **EUR/USD (EUR futures):** net position, week-over-week change, trend
- **XAU/USD (Gold futures):** net position, week-over-week change, trend

### Retail Sentiment
- **EUR/USD retail L/S ratio:** [e.g. 62% long — contrarian bearish signal]
- **XAU/USD retail L/S ratio:** [e.g. 78% long — contrarian bearish signal]

### Market Sentiment Indicators
- **Safe-Haven Demand:** [Low / Moderate / High] — 1-sentence reason
- **S&P 500:** [level, trend, risk appetite message]
- **VIX:** [level, fear/complacency reading]

### Scores (−100 extreme bearish → +100 extreme bullish)
- **EUR/USD Sentiment Score:** [±XX]
- **XAU/USD Sentiment Score:** [±XX]

---

## 4. NEXT 48-HOUR KEY EVENTS

| Time (CET) | Country | Event | Forecast | Previous | Impact | EUR/USD Effect | XAU/USD Effect |
|-----------|---------|-------|----------|----------|--------|----------------|----------------|
[populate every HIGH and MEDIUM event; convert ET times to CET (+6 h)]

**Event Risk Summary**
- Biggest EUR upside catalyst: [event + scenario]
- Biggest EUR downside catalyst: [event + scenario]
- Biggest Gold catalyst: [event + scenario]

---

## 5. EUR/USD TECHNICAL ANALYSIS

### Trend Overview
| Timeframe | Trend | Key observation |
|-----------|-------|-----------------|
| Daily     | | |
| 4H        | | |
| 1H        | | |

### Market Structure
- Phase: [Accumulation / Markup / Distribution / Markdown]
- Recent structure: [BOS/CHoCH details with exact price]
- HH/HL sequence or LH/LL sequence: [detail]

### Key Levels
| Level | Type | Significance |
|-------|------|-------------|
[minimum 6 rows — resistance, support, order blocks, FVGs, liquidity pools]

### Indicator Summary
- **EMA 20/50/200 stack:** [alignment, price position, signal]
- **RSI (14):** [value, condition, divergence if any]
- **MACD:** [histogram direction, crossover status]
- **Volume:** [above/below avg, confirmation or divergence]

### Liquidity & SMC
- **Buy-side liquidity above:** [specific levels — equal highs, stop clusters]
- **Sell-side liquidity below:** [specific levels]
- **Bullish order blocks:** [zone]
- **Bearish order blocks:** [zone]
- **Unfilled FVGs (bullish):** [range]
- **Unfilled FVGs (bearish):** [range]

### Scenarios
| Scenario | Trigger | Target 1 | Target 2 | Probability |
|---------|---------|---------|---------|-------------|
| 📈 Bullish | [exact price trigger] | | | X% |
| 📉 Bearish | [exact price trigger] | | | X% |

### Primary Trade Setup
- **Direction:** Long / Short
- **Entry:** [price or zone]
- **Stop Loss:** [price]
- **TP1:** [price]  |  **TP2:** [price]
- **Risk/Reward:** [ratio]

---

## 6. XAU/USD TECHNICAL ANALYSIS

### Trend Overview
| Timeframe | Trend | Key observation |
|-----------|-------|-----------------|
| Daily     | | |
| 4H        | | |
| 1H        | | |

### Market Structure
- Phase: [phase]
- Recent structure: [BOS/CHoCH details]
- Sequence: [HH/HL or LH/LL]

### Key Levels
| Level | Type | Significance |
|-------|------|-------------|
[minimum 6 rows]

### Indicator Summary
- **EMA 20/50/200 stack:** [alignment]
- **RSI (14):** [value + condition]
- **MACD:** [signal]
- **Volume:** [reading]

### Liquidity & SMC
- **Buy-side liquidity above:** [levels]
- **Sell-side liquidity below:** [levels]
- **Bullish order blocks:** [zone]
- **Bearish order blocks:** [zone]
- **Unfilled FVGs (bullish):** [range]
- **Unfilled FVGs (bearish):** [range]

### Scenarios
| Scenario | Trigger | Target 1 | Target 2 | Probability |
|---------|---------|---------|---------|-------------|
| 📈 Bullish | [exact price trigger] | | | X% |
| 📉 Bearish | [exact price trigger] | | | X% |

### Primary Trade Setup
- **Direction:** Long / Short
- **Entry:** [price or zone]
- **Stop Loss:** [price]
- **TP1:** [price]  |  **TP2:** [price]
- **Risk/Reward:** [ratio]

---

## 7. CORRELATIONS

| Asset | Current Level | Daily Change | Typical Relationship | EUR/USD Impact | XAU/USD Impact |
|-------|--------------|-------------|---------------------|----------------|----------------|
| DXY Index | | | Inverse to both | | |
| US 10Y Yield | | | | | |
| S&P 500 | | | | | |
| VIX | | | | | |
| Crude Oil (WTI) | | | | | |
| Silver | | | | | |

**Key Correlation Observations Today:**
1. [observation with specific numbers]
2. [observation]
3. [observation]

---

## 8. BEST TRADE SETUPS

### 🔵 Setup 1 — EUR/USD
| Parameter | Detail |
|-----------|--------|
| **Direction** | Long / Short |
| **Entry Zone** | |
| **Stop Loss** | |
| **TP1** | |
| **TP2** | |
| **Risk/Reward** | |
| **Confidence** | X% |
| **Rationale** | [2–3 sentences covering macro + technical confluence] |

### 🟡 Setup 2 — XAU/USD
| Parameter | Detail |
|-----------|--------|
| **Direction** | Long / Short |
| **Entry Zone** | |
| **Stop Loss** | |
| **TP1** | |
| **TP2** | |
| **Risk/Reward** | |
| **Confidence** | X% |
| **Rationale** | [2–3 sentences covering macro + technical confluence] |

---

## 9. CONCLUSION

**Today's Main Theme:** [1 sentence]

**Biggest Opportunity:** [specific trade/scenario with brief rationale]

**Biggest Risk:** [what could invalidate the primary bias]

**Key Levels to Watch:**
- EUR/USD: [3–4 critical levels]
- XAU/USD: [3–4 critical levels]

**Final Bias:**
- **EUR/USD:** [Bullish / Bearish / Neutral — 1-sentence conviction statement]
- **XAU/USD:** [Bullish / Bearish / Neutral — 1-sentence conviction statement]

---
*Generated {utc_str} UTC | Prices at time of generation*
"""


# ── main generation function ───────────────────────────────────────────────────

def generate_brief(snapshot: dict, eurusd_tech: dict, xauusd_tech: dict,
                   calendar: list[dict]) -> str:
    """Call Claude API and return the formatted brief as a string."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    now = datetime.now(timezone.utc)
    today_str = now.strftime("%A, %B %d, %Y")
    utc_str   = now.strftime("%H:%M UTC")

    prompt = _build_prompt(snapshot, eurusd_tech, xauusd_tech, calendar, today_str, utc_str)

    logger.info("Calling Claude API (claude-opus-4-8) …")
    response = client.messages.create(
        model="claude-opus-4-8",
        max_tokens=16384,
        system=_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )

    return response.content[0].text
