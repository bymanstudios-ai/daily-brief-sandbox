"""
Entry point for the daily brief pipeline.

Run manually:
    python main.py

Or let schedule_runner.py call it automatically every weekday morning.
"""

import logging
import os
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


def run() -> str:
    """
    Full pipeline:
      1. Fetch market snapshot + technicals
      2. Fetch economic calendar
      3. Generate brief with Claude
      4. Create Google Doc
      5. Send to Telegram

    Returns the Google Doc URL.
    """
    now = datetime.now(timezone.utc)
    logger.info("=== Daily Brief — %s ===", now.strftime("%Y-%m-%d %H:%M UTC"))

    # ── 1. Market data ─────────────────────────────────────────────────────────
    logger.info("[1/5] Fetching market data…")
    from daily_brief.market_data import get_market_snapshot, get_technical_data

    snapshot        = get_market_snapshot()
    eurusd_tech     = get_technical_data("EURUSD=X", "EURUSD")
    xauusd_tech     = get_technical_data("GC=F",     "XAUUSD")

    # ── 2. Economic calendar ───────────────────────────────────────────────────
    logger.info("[2/5] Fetching economic calendar…")
    from daily_brief.calendar import get_economic_calendar
    calendar = get_economic_calendar()
    logger.info("Found %d HIGH/MEDIUM events.", len(calendar))

    # ── 3. Generate brief ──────────────────────────────────────────────────────
    logger.info("[3/5] Generating brief with Claude…")
    from daily_brief.brief_generator import generate_brief
    brief_text = generate_brief(snapshot, eurusd_tech, xauusd_tech, calendar)
    logger.info("Brief generated (%d chars).", len(brief_text))

    # ── 4. Google Doc (optional — skipped if GOOGLE_CREDENTIALS_FILE not set) ──
    doc_url = None
    creds_file = os.environ.get("GOOGLE_CREDENTIALS_FILE", "")
    if creds_file and os.path.exists(creds_file):
        logger.info("[4/5] Creating Google Doc…")
        from daily_brief.google_doc import create_google_doc
        title = f"Daily Trading Brief — {now.strftime('%A, %B %d, %Y')}"
        doc_url, _ = create_google_doc(title, brief_text)
        logger.info("Google Doc: %s", doc_url)
    else:
        logger.info("[4/5] Skipping Google Doc (GOOGLE_CREDENTIALS_FILE not configured).")

    # ── 5. Telegram ────────────────────────────────────────────────────────────
    logger.info("[5/6] Sending to Telegram…")
    from daily_brief.telegram_sender import send_brief as telegram_send
    telegram_send(brief_text, doc_url)
    logger.info("Telegram notification sent.")

    # ── 6. Slack ──────────────────────────────────────────────────────────────
    slack_token = os.environ.get("SLACK_BOT_TOKEN", "")
    if slack_token:
        logger.info("[6/6] Sending to Slack…")
        from daily_brief.slack_sender import send_brief as slack_send
        slack_send(brief_text, doc_url)
        logger.info("Slack message posted.")
    else:
        logger.info("[6/6] Skipping Slack (SLACK_BOT_TOKEN not configured).")

    logger.info("=== Done. ===")
    return doc_url


if __name__ == "__main__":
    try:
        url = run()
        print(f"\n✅  Brief ready: {url}")
    except Exception as exc:
        logger.exception("Fatal error: %s", exc)
        sys.exit(1)
