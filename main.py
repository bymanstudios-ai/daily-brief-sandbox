"""
Entry point for the daily brief pipeline.

Run manually:
    python main.py

Or let schedule_runner.py call it automatically every weekday morning.
"""

import logging
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def run() -> None:
    """
    Full pipeline:
      1. Fetch market snapshot + technicals
      2. Fetch economic calendar
      3. Generate brief with Claude
      4. Send full brief to Telegram (split into per-section messages)
    """
    now = datetime.now(timezone.utc)
    logger.info("=== Daily Brief — %s ===", now.strftime("%Y-%m-%d %H:%M UTC"))

    # ── 1. Market data ─────────────────────────────────────────────────────────
    logger.info("[1/4] Fetching market data…")
    from daily_brief.market_data import get_market_snapshot, get_technical_data

    snapshot    = get_market_snapshot()
    eurusd_tech = get_technical_data("EURUSD=X", "EURUSD")
    xauusd_tech = get_technical_data("GC=F",     "XAUUSD")

    # ── 2. Economic calendar ───────────────────────────────────────────────────
    logger.info("[2/4] Fetching economic calendar…")
    from daily_brief.calendar import get_economic_calendar
    calendar = get_economic_calendar()
    logger.info("Found %d HIGH/MEDIUM events.", len(calendar))

    # ── 3. Generate brief ──────────────────────────────────────────────────────
    logger.info("[3/4] Generating brief with Claude…")
    from daily_brief.brief_generator import generate_brief
    brief_text = generate_brief(snapshot, eurusd_tech, xauusd_tech, calendar)
    logger.info("Brief generated (%d chars).", len(brief_text))

    # ── 4. Telegram ────────────────────────────────────────────────────────────
    logger.info("[4/4] Sending to Telegram…")
    from daily_brief.telegram_sender import send_brief
    send_brief(brief_text)
    logger.info("=== Done. ===")


if __name__ == "__main__":
    try:
        run()
        print("\n✅  Brief sent to Telegram.")
    except Exception as exc:
        logger.exception("Fatal error: %s", exc)
        sys.exit(1)
