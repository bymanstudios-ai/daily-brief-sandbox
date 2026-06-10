"""
Generates the AI news brief using Claude with server-side web search.
Searches the last 24 hours for the top 3 AI stories (model releases,
product launches, concrete benchmark results) and formats them for Slack.
"""

import logging
import os
from datetime import datetime, timezone

import anthropic

logger = logging.getLogger(__name__)

_SYSTEM = """\
You are an AI research analyst at an AI Business Optimisations consultancy. \
Your sole job is to scan the latest AI news and surface the three highest-signal \
stories from the past 24 hours that matter for businesses using AI to optimise \
their operations.

Focus ONLY on:
- New model releases with concrete capabilities or benchmark scores
- Major product launches that ship tangible new AI functionality
- Concrete benchmark results showing meaningful capability improvements

Skip entirely:
- Funding announcements
- Opinion pieces, analysis, or editorials
- Rumours or unconfirmed leaks
- Restatements of older news

Format your output as EXACTLY three story blocks, each with:
HEADLINE: [the news headline]
WHAT SHIPPED: [one sentence on exactly what was released or launched]
WHY IT MATTERS: [one sentence on why this is relevant for an AI Business Optimisations business]
SOURCE: [the URL]

Separate each block with a blank line.
After the three blocks add one final line:
BRIEFING DATE: [today's date]

Do not include any other text, preamble, or summary.\
"""


def generate_ai_news_brief() -> str:
    """Use Claude with server-side web search to generate the AI news brief.

    Returns plain-text brief with 3 stories.
    """
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    now = datetime.now(timezone.utc)
    today_str = now.strftime("%A, %B %d, %Y")

    prompt = (
        f"Today is {today_str}. Search the web for the most significant AI news "
        "from the last 24 hours. Focus on model releases, major product launches, "
        "and concrete benchmark results. Skip funding announcements and opinion pieces. "
        "Pick the three highest-signal stories and format them exactly as instructed."
    )

    messages = [{"role": "user", "content": prompt}]
    tools = [{"type": "web_search_20250305", "name": "web_search"}]

    max_continuations = 5
    for _ in range(max_continuations):
        logger.info("Calling Claude API with web search…")
        response = client.messages.create(
            model="claude-opus-4-8",
            max_tokens=4096,
            system=_SYSTEM,
            tools=tools,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            break

        if response.stop_reason == "pause_turn":
            # Server-side loop hit its iteration limit; re-send to continue.
            messages = [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": response.content},
            ]
            continue

        # Any other stop reason (max_tokens, tool_use etc.) — just break and
        # extract whatever text was produced.
        break

    text_parts = [
        block.text
        for block in response.content
        if hasattr(block, "text") and block.type == "text"
    ]
    return "\n".join(text_parts).strip()
