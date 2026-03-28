"""
Public RSS feeds — no API key, no signup quota (unlike NewsAPI).

Uses Google News RSS search (open URL format). Results are cached by the caller.
Be reasonable: we fetch only when the dashboard loads and respect NEWS_CACHE_TTL_SECONDS.

Note: Google or publishers may change RSS layout; this is best-effort. For legal/commercial
scale use, prefer licensed feeds or official APIs.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote_plus

import feedparser
import requests

logger = logging.getLogger(__name__)

# Browser-like UA — many RSS endpoints reject empty / bot-looking clients.
_DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 CrisisCommand/1.0"
)


def _clean_title(t: str) -> str:
    t = (t or "").replace("\n", " ").strip()
    # Google sometimes appends " - SourceName"
    return re.sub(r"\s+", " ", t).strip()


def _entry_to_article(entry: Any) -> dict[str, str] | None:
    title = _clean_title(getattr(entry, "title", "") or "")
    if not title or title.lower().startswith("[removed]"):
        return None
    link = str(getattr(entry, "link", "") or "").strip()
    pub = ""
    if hasattr(entry, "published"):
        pub = str(entry.published or "")
    elif hasattr(entry, "updated"):
        pub = str(entry.updated or "")
    source = "RSS"
    if hasattr(entry, "source"):
        s = entry.source
        if isinstance(s, dict):
            source = str(s.get("title") or s.get("href") or "RSS")
        elif s:
            source = str(getattr(s, "title", s) or "RSS")
    # Google News entries often put outlet in title after " - "
    if " - " in title and source in ("RSS", "News (RSS)"):
        parts = title.rsplit(" - ", 1)
        if len(parts) == 2 and len(parts[1]) < 80:
            title, maybe_src = parts[0].strip(), parts[1].strip()
            if maybe_src:
                source = maybe_src
    return {
        "title": title,
        "source": source,
        "publishedAt": pub,
        "url": link,
    }


def _fetch_feed(url: str, timeout: float = 20.0) -> list[dict[str, str]]:
    try:
        r = requests.get(
            url,
            headers={"User-Agent": _DEFAULT_UA, "Accept": "application/rss+xml, application/xml, */*"},
            timeout=timeout,
        )
        r.raise_for_status()
        parsed = feedparser.parse(r.content)
        out: list[dict[str, str]] = []
        for entry in getattr(parsed, "entries", []) or []:
            art = _entry_to_article(entry)
            if art:
                out.append(art)
        return out
    except Exception as e:
        logger.warning("RSS fetch failed %s: %s", url[:80], e)
        return []


def _dedupe(articles: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    uniq: list[dict[str, str]] = []
    for a in articles:
        key = re.sub(r"\W+", "", (a.get("title") or "").lower())[:120]
        if not key or key in seen:
            continue
        seen.add(key)
        uniq.append(a)
    return uniq


def fetch_rss_crisis_news(state_name: str, max_total: int = 14) -> list[dict[str, str]]:
    """
    Pull India-relevant headlines from public RSS (Google News search).

    No API key required. Returns [] only if all feeds fail.
    """
    state = (state_name or "").strip()
    if not state:
        return []

    queries = [
        f"{state} India (crime OR police OR accident OR court OR safety OR violence)",
        f"{state} India news",
        "India (crime OR police OR safety OR accident) -sport -cricket match",
    ]

    merged: list[dict[str, str]] = []
    for q in queries:
        enc = quote_plus(q)
        url = f"https://news.google.com/rss/search?q={enc}&hl=en-IN&gl=IN&ceid=IN:en"
        merged.extend(_fetch_feed(url))
        if len(merged) >= max_total:
            break

    merged = _dedupe(merged)
    return merged[:max_total]
