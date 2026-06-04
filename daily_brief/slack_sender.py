"""
Posts the daily brief to a Slack channel via the Slack Web API.

Required env vars:
  SLACK_BOT_TOKEN   — xoxb-... token with chat:write and files:write scopes
  SLACK_CHANNEL_ID  — channel ID (e.g. C0B7C0Q5L01) or #channel-name

Optional:
  SLACK_THREAD_TS   — post as a reply to an existing thread
"""

import logging
import os
import re

import requests as http

logger = logging.getLogger(__name__)

_SLACK_POST_URL  = "https://slack.com/api/chat.postMessage"
_SLACK_FILE_URL  = "https://slack.com/api/files.upload"
_MAX_BLOCK_CHARS = 3000   # Slack section block text limit


# ── helpers ──────────────────────────────────────────────────────────────────

def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _md_to_slack(text: str) -> str:
    """Light conversion: Markdown bold/italic → Slack mrkdwn."""
    text = re.sub(r"\*\*(.*?)\*\*", r"*\1*", text)   # **bold** → *bold*
    text = re.sub(r"__(.*?)__",     r"*\1*", text)
    text = re.sub(r"\*(.*?)\*",     r"_\1_", text)    # *italic* → _italic_
    return text


def _split_sections(brief_text: str) -> list[str]:
    """
    Split the brief by ## headings into chunks ≤ _MAX_BLOCK_CHARS each.
    Each chunk starts with the heading line.
    """
    chunks, current = [], []
    for line in brief_text.splitlines(keepends=True):
        if re.match(r"^##\s", line) and current:
            chunks.append("".join(current))
            current = []
        current.append(line)
    if current:
        chunks.append("".join(current))

    # Further split any oversized chunk
    result = []
    for chunk in chunks:
        while len(chunk) > _MAX_BLOCK_CHARS:
            split_at = chunk.rfind("\n", 0, _MAX_BLOCK_CHARS)
            if split_at == -1:
                split_at = _MAX_BLOCK_CHARS
            result.append(chunk[:split_at])
            chunk = chunk[split_at:]
        result.append(chunk)
    return [c for c in result if c.strip()]


def _build_blocks(brief_text: str, doc_url: str | None, today: str) -> list[dict]:
    """Build Slack Block Kit payload from the brief text."""
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"📊 Daily Trading Brief — {today}",
                "emoji": True,
            },
        },
        {"type": "divider"},
    ]

    for chunk in _split_sections(brief_text):
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": _md_to_slack(chunk.strip())},
        })
        blocks.append({"type": "divider"})

    if doc_url:
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"📄 *<{doc_url}|Open full analysis in Google Docs →>*",
            },
        })

    return blocks


# ── public API ────────────────────────────────────────────────────────────────

def send_brief(brief_text: str, doc_url: str | None = None) -> dict:
    """
    Post the daily brief to the configured Slack channel.
    Sends a header message first, then uploads the full brief as a text file
    (avoids Slack's block-count limits for long documents).

    Returns the Slack API response dict for the header message.
    """
    token      = os.environ["SLACK_BOT_TOKEN"]
    channel_id = os.environ.get("SLACK_CHANNEL_ID", "#forex")

    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")

    # ── 1. Post a concise header message with key summary ────────────────────
    summary_blocks = _build_blocks(brief_text[:_MAX_BLOCK_CHARS * 3], doc_url, today)

    resp = http.post(
        _SLACK_POST_URL,
        headers=_headers(token),
        json={
            "channel":   channel_id,
            "text":      f"📊 Daily Trading Brief — {today}",
            "blocks":    summary_blocks,
            "unfurl_links": False,
        },
        timeout=30,
    )
    resp.raise_for_status()
    result = resp.json()
    if not result.get("ok"):
        raise RuntimeError(f"Slack postMessage failed: {result.get('error')}")

    thread_ts = result["ts"]
    logger.info("Slack header message posted (ts=%s)", thread_ts)

    # ── 2. Upload the full brief as a text file in the same thread ────────────
    upload_resp = http.post(
        _SLACK_FILE_URL,
        headers={"Authorization": f"Bearer {token}"},
        data={
            "channels":  channel_id,
            "thread_ts": thread_ts,
            "filename":  f"daily_brief_{today.replace(', ', '_').replace(' ', '_')}.md",
            "title":     f"Full Brief — {today}",
            "filetype":  "post",
        },
        files={"file": ("brief.md", brief_text.encode(), "text/markdown")},
        timeout=60,
    )
    upload_resp.raise_for_status()
    upload_result = upload_resp.json()
    if not upload_result.get("ok"):
        logger.warning("Slack file upload failed: %s", upload_result.get("error"))
    else:
        logger.info("Full brief uploaded as Slack file.")

    return result
