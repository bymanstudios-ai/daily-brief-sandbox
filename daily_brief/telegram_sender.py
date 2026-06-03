"""
Sends the full daily brief directly to a Telegram chat/channel, split into
per-section messages so each one stays under the 4096-char API limit.

Requires:
  TELEGRAM_BOT_TOKEN  — from @BotFather
  TELEGRAM_CHAT_ID    — private chat ID, group ID, or @channel_username
"""

import logging
import os
import re
import time

import requests as http

logger = logging.getLogger(__name__)

_API  = "https://api.telegram.org/bot{token}/{method}"
_MAX  = 4096


# ── markdown → Telegram HTML ──────────────────────────────────────────────────

def _to_html(text: str) -> str:
    """Convert the Markdown subset Claude uses into Telegram-safe HTML."""
    lines = []
    for line in text.splitlines():
        # Headings → bold
        if line.startswith("### "):
            line = f"<b>{_esc(line[4:])}</b>"
        elif line.startswith("## "):
            line = f"\n<b>── {_esc(line[3:])} ──</b>"
        elif line.startswith("# "):
            line = f"<b>{_esc(line[2:])}</b>"
        else:
            # Horizontal rules → thin separator
            if re.match(r"^[-─]{3,}\s*$", line):
                line = "─" * 28
            else:
                # Bullet points
                line = re.sub(r"^\s*[-*]\s+", "• ", line)
                # Bold **text**
                line = re.sub(r"\*\*(.*?)\*\*", lambda m: f"<b>{_esc(m.group(1))}</b>", line)
                # Italic _text_ or *text* (only when surrounded by non-word chars)
                line = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", lambda m: f"<i>{_esc(m.group(1))}</i>", line)
                # Escape remaining plain text
                line = _esc_body(line)

        lines.append(line)

    return "\n".join(lines)


def _esc(s: str) -> str:
    """Escape HTML special chars in a string that is NOT yet HTML."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _esc_body(line: str) -> str:
    """Escape untagged HTML chars without double-escaping already-inserted tags."""
    # Split on existing <b>/<i> tags, escape only the text parts
    parts = re.split(r"(</?[bi]>)", line)
    return "".join(
        p if p.startswith("<") else p.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        for p in parts
    )


# ── section splitting ─────────────────────────────────────────────────────────

def _split_sections(brief_text: str) -> list[str]:
    """
    Split the brief at every '## N.' boundary.
    The title line (# ...) is prepended to section 1.
    Each returned string is a self-contained section.
    """
    sections: list[str] = []
    current: list[str] = []

    for line in brief_text.splitlines():
        if re.match(r"^## \d+\.", line) and current:
            sections.append("\n".join(current))
            current = [line]
        else:
            current.append(line)

    if current:
        sections.append("\n".join(current))

    return [s.strip() for s in sections if s.strip()]


def _chunk(text: str, limit: int = _MAX) -> list[str]:
    """Hard-split a single string into ≤ limit-char pieces at newline boundaries."""
    if len(text) <= limit:
        return [text]

    pieces: list[str] = []
    buf = ""
    for line in text.splitlines(keepends=True):
        if len(buf) + len(line) > limit:
            if buf:
                pieces.append(buf.rstrip())
            buf = line
        else:
            buf += line
    if buf.strip():
        pieces.append(buf.rstrip())
    return pieces


# ── Telegram API ──────────────────────────────────────────────────────────────

def _post(token: str, chat_id: str, html: str) -> dict:
    url = _API.format(token=token, method="sendMessage")
    resp = http.post(url, json={
        "chat_id":                  chat_id,
        "text":                     html,
        "parse_mode":               "HTML",
        "disable_web_page_preview": True,
    }, timeout=30)
    resp.raise_for_status()
    return resp.json()


def send_brief(brief_text: str, doc_url: str | None = None) -> None:
    """
    Send the full brief to Telegram split into one message per section.
    doc_url is accepted for API compatibility but ignored (no Google Doc needed).
    """
    token   = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")

    # Header message
    header = (
        f"📊 <b>Daily Trading Brief</b>\n"
        f"📅 <b>{today}</b>\n"
        f"{'─' * 28}\n"
        f"<i>EUR/USD · XAU/USD · Full 9-section analysis below</i>"
    )
    _post(token, chat_id, header)
    time.sleep(0.5)

    sections = _split_sections(brief_text)
    msg_count = 0

    for section in sections:
        html = _to_html(section)
        for piece in _chunk(html):
            if not piece.strip():
                continue
            _post(token, chat_id, piece)
            msg_count += 1
            if msg_count % 3 == 0:
                time.sleep(0.5)   # stay well inside Telegram rate limits

    logger.info("Brief sent: %d messages.", msg_count + 1)
