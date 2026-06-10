"""
Long-running scheduler: runs the daily brief every weekday at BRIEF_TIME_UTC
(default 06:00 UTC = 07:00 CET, before the European open).

Usage:
    python schedule_runner.py

Or as a systemd service — see the README for a sample unit file.
"""

import logging
import os
from datetime import datetime, timezone

import schedule
import time

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def _job():
    """Only execute on Monday–Friday."""
    weekday = datetime.now(timezone.utc).weekday()   # 0=Mon … 6=Sun
    if weekday >= 5:
        logger.info("Weekend — skipping brief.")
        return
    try:
        from main import run
        url = run()
        logger.info("Brief dispatched: %s", url)
    except Exception:
        logger.exception("Trading brief pipeline failed.")

    try:
        from ai_news_main import run as run_ai_news
        run_ai_news()
    except Exception:
        logger.exception("AI news brief pipeline failed.")


run_time = os.environ.get("BRIEF_TIME_UTC", "06:00")
schedule.every().day.at(run_time).do(_job)
logger.info("Scheduler started — brief will run at %s UTC on weekdays.", run_time)

while True:
    schedule.run_pending()
    time.sleep(30)
