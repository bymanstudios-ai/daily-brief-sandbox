"""
Uses Claude (claude-opus-4-8) to filter raw AI news articles down to the three
highest-signal stories and format them as a plain-text Slack brief.
"""

import logging
import os
from datetime import datetime, timezone

import anthropic

logger = logging.getLogger(__name__)

_SYSTEM = (
    "You are an AI intelligence analyst writing for senior leadership at an "
    "AI Business Optimisation consultancy. Your job is to filter signal from "
    "noise in the daily AI news cycle and surface only what is operationally "
    "relevant to a firm that designs and deploys AI-driven process automation "
    "for mid-to-large enterprises."
)


def _build_prompt(articles: list[dict], today_str: str) -> str:
    articles_block = "\n\n".join(
        f"TITLE: {a['title']}\n"
        f"SOURCE: {a['source']}\n"
        f"URL: {a['url']}\n"
        f"DATE: {a['date']}\n"
        f"SNIPPET: {a['snippet']}"
        for a in articles
    )

    return f"""\
Today is {today_str}.

Below are raw AI news articles collected in the last 24 hours. Apply these rules:

EXCLUDE: funding rounds, valuation announcements, opinion pieces, editorials, \
executive hires, partnership announcements without a concrete shipped product, \
regulatory speculation.

INCLUDE: model releases (open-source or proprietary), major product launches \
with concrete new capabilities, published benchmark results.

From the articles that pass the filter, SELECT the 3 highest-signal stories \
for an AI Business Optimisation firm. Rank by operational relevance: prefer \
stories that change cost structures, unlock new automation capabilities, or \
shift the competitive landscape of deployable AI.

For each story output EXACTLY this format (no extra commentary):

DAILY AI BRIEF — {today_str}

1. [HEADLINE]
SHIPPED: [One precise sentence — include model name, benchmark scores, or API \
details where available.]
IMPACT: [One sentence — direct business implication for an AI Business \
Optimisation firm: cost, capability, or competitive dynamics.]
SOURCE: [URL]

2. [HEADLINE]
SHIPPED: ...
IMPACT: ...
SOURCE: ...

3. [HEADLINE]
SHIPPED: ...
IMPACT: ...
SOURCE: ...

If fewer than 3 stories qualify, note that clearly rather than padding with \
low-signal content. Do not add any text outside the format above.

--- ARTICLES ---
{articles_block}
"""


def generate_ai_brief(articles: list[dict]) -> str:
    """Call Claude and return the formatted brief string."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    today_str = datetime.now(timezone.utc).strftime("%A, %B %d, %Y")

    logger.info("Calling Claude (claude-opus-4-8) to generate AI news brief…")
    response = client.messages.create(
        model="claude-opus-4-8",
        max_tokens=1500,
        system=_SYSTEM,
        messages=[{"role": "user", "content": _build_prompt(articles, today_str)}],
    )
    return response.content[0].text
