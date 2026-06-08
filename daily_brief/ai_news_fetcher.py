"""
Fetches recent AI news articles via the Serper API (google.serper.dev).
Runs three targeted queries scoped to the last 24 hours, deduplicates by URL,
and returns a flat list of article dicts for downstream filtering by Claude.
"""

import logging
import os

import requests

logger = logging.getLogger(__name__)

_QUERIES = [
    "AI model release launched site:techcrunch.com OR site:theverge.com OR site:venturebeat.com OR site:arxiv.org OR site:openai.com OR site:anthropic.com OR site:deepmind.google OR site:mistral.ai",
    "large language model released benchmark 2026",
    "AI product launch new capability API 2026",
]

_SERPER_URL = "https://google.serper.dev/news"


def fetch_ai_news() -> list[dict]:
    """Return deduplicated articles from the last 24 hours across all queries."""
    api_key = os.environ["SERPER_API_KEY"]
    headers = {"X-API-KEY": api_key, "Content-Type": "application/json"}

    articles: list[dict] = []
    seen_urls: set[str] = set()

    for query in _QUERIES:
        payload = {"q": query, "num": 10, "tbs": "qdr:d"}  # tbs=qdr:d → last 24 h
        try:
            resp = requests.post(_SERPER_URL, json=payload, headers=headers, timeout=15)
            resp.raise_for_status()
            for item in resp.json().get("news", []):
                url = item.get("link", "")
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    articles.append({
                        "title":   item.get("title", ""),
                        "snippet": item.get("snippet", ""),
                        "url":     url,
                        "source":  item.get("source", ""),
                        "date":    item.get("date", ""),
                    })
        except Exception as exc:
            logger.warning("Serper query failed (%s): %s", query[:50], exc)

    logger.info("Fetched %d unique articles from Serper.", len(articles))
    return articles
