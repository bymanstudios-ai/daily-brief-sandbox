"""
Posts a plain-text message to Slack via an Incoming Webhook URL.
Set SLACK_WEBHOOK_URL in the environment (or .env).
"""

import logging
import os

import requests

logger = logging.getLogger(__name__)


def send_to_slack(text: str) -> None:
    """POST text to the configured Slack incoming webhook."""
    webhook_url = os.environ["SLACK_WEBHOOK_URL"]
    resp = requests.post(
        webhook_url,
        json={"text": text},
        timeout=15,
    )
    resp.raise_for_status()
    logger.info("Message posted to Slack (%d chars).", len(text))
