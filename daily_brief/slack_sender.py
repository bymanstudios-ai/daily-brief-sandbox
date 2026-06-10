"""
Posts the AI news brief to a Slack channel via the Slack Web API.
Requires SLACK_BOT_TOKEN and SLACK_AI_BRIEF_CHANNEL_ID env vars.
"""

import logging
import os

import requests

logger = logging.getLogger(__name__)


def post_ai_brief_to_slack(brief_text: str) -> None:
    """Post the formatted AI brief to the configured Slack channel."""
    token = os.environ["SLACK_BOT_TOKEN"]
    channel_id = os.environ["SLACK_AI_BRIEF_CHANNEL_ID"]

    payload = {"channel": channel_id, "text": brief_text}
    resp = requests.post(
        "https://slack.com/api/chat.postMessage",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Slack API error: {data.get('error', 'unknown')}")
    logger.info("AI brief posted to Slack channel %s.", channel_id)
