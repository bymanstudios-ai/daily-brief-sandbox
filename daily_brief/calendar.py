"""
Fetches the high/medium-impact economic calendar events for the next 48 hours
from the Forex Factory XML feed.
"""

import logging
import requests
import xml.etree.ElementTree as ET
from datetime import date, timedelta, datetime

logger = logging.getLogger(__name__)

_FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DailyBriefBot/1.0)"}


def get_economic_calendar() -> list[dict]:
    """
    Return HIGH and MEDIUM impact events for today and tomorrow.
    Each event dict: title, country, date, time, impact, forecast, previous, actual.
    """
    try:
        resp = requests.get(_FF_URL, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("Could not fetch Forex Factory calendar: %s", exc)
        return []

    today    = date.today()
    tomorrow = today + timedelta(days=1)
    day_after = today + timedelta(days=2)

    events = []
    try:
        root = ET.fromstring(resp.content)
        for ev in root.findall("event"):
            impact = ev.findtext("impact", "").strip().upper()
            if impact not in ("HIGH", "MEDIUM"):
                continue

            date_str = ev.findtext("date", "").strip()
            try:
                ev_date = datetime.strptime(date_str, "%m-%d-%Y").date()
            except ValueError:
                continue

            if ev_date < today or ev_date >= day_after:
                continue

            # Convert time to CET label (FF feed is already in Eastern; add note)
            time_str = ev.findtext("time", "All Day").strip()

            events.append({
                "title":    ev.findtext("title",    "").strip(),
                "country":  ev.findtext("country",  "").strip(),
                "date":     date_str,
                "time_et":  time_str,
                "impact":   impact,
                "forecast": ev.findtext("forecast", "N/A").strip() or "N/A",
                "previous": ev.findtext("previous", "N/A").strip() or "N/A",
                "actual":   ev.findtext("actual",   "").strip(),
            })
    except ET.ParseError as exc:
        logger.warning("XML parse error: %s", exc)
        return []

    # Sort by date then time
    events.sort(key=lambda e: (e["date"], e["time_et"]))
    return events
