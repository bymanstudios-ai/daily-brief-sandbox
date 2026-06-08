"""
Entry point for the AI news brief pipeline.

Run manually:
    python ai_news_main.py

Or let the GitHub Actions workflow call it every weekday morning.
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
    now = datetime.now(timezone.utc)
    logger.info("=== AI News Brief — %s ===", now.strftime("%Y-%m-%d %H:%M UTC"))

    logger.info("[1/3] Fetching AI news from the last 24 hours…")
    from daily_brief.ai_news_fetcher import fetch_ai_news
    articles = fetch_ai_news()

    if not articles:
        logger.warning("No articles returned — aborting.")
        sys.exit(1)

    logger.info("[2/3] Generating brief with Claude…")
    from daily_brief.ai_brief_generator import generate_ai_brief
    brief = generate_ai_brief(articles)
    logger.info("Brief generated (%d chars).", len(brief))

    logger.info("[3/3] Posting to Slack #daily-ai-brief…")
    from daily_brief.slack_sender import send_to_slack
    send_to_slack(brief)

    logger.info("=== Done. ===")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        logger.exception("Fatal error: %s", exc)
        sys.exit(1)
