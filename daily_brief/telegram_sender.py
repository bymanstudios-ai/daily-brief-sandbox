"""
Sends the daily brief summary + Google Doc link via the Telegram Bot API.

Requires:
  TELEGRAM_BOT_TOKEN  — from @BotFather
  TELEGRAM_CHAT_ID    — private chat ID, group ID, or @channel_username
"""

import logging
import os
import re

import requests as http

logger = logging.getLogger(__name__)

_MAX_MSG = 4096  # Telegram limit


def _extract_summary(brief_text: str) -> str:
    """Pull SUMMARY, BEST TRADE SETUPS, and CONCLUSION sections for the teaser."""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in brief_text.splitlines():
        m = re.match(r"^##?\s+\d+\.\s+(.*)", line)
        if m:
            current = m.group(1).strip().upper()
            sections[current] = []
        elif current:
            sections[current].append(line)

    _TEASER_SECTIONS = (
        ("SUMMARY",          20),
        ("BEST TRADE SETUPS", 25),
        ("CONCLUSION",       20),
    )

    parts = []
    for key, max_lines in _TEASER_SECTIONS:
        if key in sections:
            body = "\n".join(sections[key][:max_lines]).strip()
            if body:
                parts.append(f"<b>{key.title()}</b>\n{body}")

    return "\n\n".join(parts) if parts else ""


def send_brief(brief_text: str, doc_url: str) -> dict:
    """
    Send a concise brief teaser + Google Doc link to the configured Telegram chat.
    Returns the Telegram API response dict.
    """
    token   = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")

    summary = _extract_summary(brief_text)

    # Strip markdown bold (**text**) for plain HTML rendering
    summary = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", summary)
    # Strip remaining asterisks
    summary = summary.replace("*", "")
    # Remove markdown table rows and horizontal rules
    summary = "\n".join(
        l for l in summary.splitlines()
        if not re.match(r"^\s*\|", l) and not re.match(r"^[-—]{3,}", l)
    )

    header = (
        f"📊 <b>Daily Trading Brief</b>\n"
        f"📅 {today}\n"
        f"{'─' * 32}\n\n"
    )
    if doc_url:
        footer = f"\n\n{'─' * 32}\n📄 <a href=\"{doc_url}\">Open Full Analysis in Google Docs →</a>"
    else:
        footer = f"\n\n{'─' * 32}\n📊 <i>Daily Trading Brief — {today}</i>"

    body = header + summary + footer
    if len(body) > _MAX_MSG:
        max_summary = _MAX_MSG - len(header) - len(footer) - 20
        summary = summary[:max_summary] + "…"
        body = header + summary + footer

    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id":                  chat_id,
        "text":                     body,
        "parse_mode":               "HTML",
        "disable_web_page_preview": False,
    }

    resp = http.post(api_url, json=payload, timeout=30)
    resp.raise_for_status()
    result = resp.json()
    logger.info("Telegram message sent (message_id=%s)", result.get("result", {}).get("message_id"))
    return result
