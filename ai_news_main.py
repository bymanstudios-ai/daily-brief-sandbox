"""
Entry point for the AI news brief pipeline.

Run manually:
    python ai_news_main.py

Or scheduled via schedule_runner.py / GitHub Actions.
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


def _build_slack_message(brief_text: str, now: datetime) -> str:
    date_str = now.strftime("%A, %B %d, %Y")
    header = f"*DAILY AI BRIEF — {date_str}*\n{'━' * 38}\n"
    footer = "\n" + "━" * 38 + "\n_Covers model releases, product launches & concrete benchmark results only._"
    return header + brief_text + footer


def run() -> None:
    now = datetime.now(timezone.utc)
    logger.info("=== AI News Brief — %s ===", now.strftime("%Y-%m-%d %H:%M UTC"))

    logger.info("[1/2] Generating AI news brief with Claude web search…")
    from daily_brief.ai_news_brief import generate_ai_news_brief
    brief_text = generate_ai_news_brief()
    logger.info("Brief generated (%d chars).", len(brief_text))

    logger.info("[2/2] Posting to Slack…")
    from daily_brief.slack_sender import post_ai_brief_to_slack
    slack_message = _build_slack_message(brief_text, now)
    post_ai_brief_to_slack(slack_message)
    logger.info("Done.")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        logger.exception("Fatal error: %s", exc)
        sys.exit(1)
