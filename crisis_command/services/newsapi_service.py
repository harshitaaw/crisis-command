from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv


logger = logging.getLogger(__name__)

# Cache successful live responses so reopening the dashboard does not burn the daily quota.
_NEWS_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}

EVERYTHING_ENDPOINT = "https://newsapi.org/v2/everything"
TOP_HEADLINES_ENDPOINT = "https://newsapi.org/v2/top-headlines"


def _load_env() -> None:
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / ".env")
    load_dotenv()


def _normalize_articles(raw: list[Any]) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        source_obj = item.get("source") if isinstance(item.get("source"), dict) else {}
        source = str(source_obj.get("name") or "Unknown source").strip()
        published_at = str(item.get("publishedAt") or "").strip()
        if not title or title.lower().startswith("[removed]"):
            continue
        results.append(
            {
                "title": title,
                "source": source,
                "publishedAt": published_at,
                "url": url,
            }
        )
    return results


def _payload_error_message(payload: dict[str, Any]) -> str | None:
    if payload.get("status") == "error":
        return str(payload.get("message") or payload.get("code") or "NewsAPI error")
    return None


def _quota_from_api_message(msg: str) -> bool:
    m = msg.lower()
    return any(
        x in m
        for x in (
            "maximum",
            "limit",
            "quota",
            "too many requests",
            "rate limit",
            "upgrade your plan",
            "requests per day",
        )
    )


def _fetch_everything(api_key: str, state_name: str) -> tuple[list[dict[str, str]], str | None]:
    query = f'"{state_name}" crime OR crisis OR accident OR violence India'
    params = {
        "q": query,
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": 12,
        "apiKey": api_key,
    }
    resp = requests.get(EVERYTHING_ENDPOINT, params=params, timeout=15)
    resp.raise_for_status()
    payload: dict[str, Any] = resp.json()
    err = _payload_error_message(payload)
    if err:
        logger.warning("NewsAPI /everything: %s", err)
        if _quota_from_api_message(err):
            return [], "rate_limited"
        return [], None
    articles = payload.get("articles", [])
    if not isinstance(articles, list):
        return [], None
    return _normalize_articles(articles), None


def _fetch_top_headlines_india(api_key: str, state_name: str) -> tuple[list[dict[str, str]], str | None]:
    params = {
        "country": "in",
        "pageSize": 15,
        "apiKey": api_key,
        "q": f"{state_name} crime",
    }
    resp = requests.get(TOP_HEADLINES_ENDPOINT, params=params, timeout=15)
    resp.raise_for_status()
    payload: dict[str, Any] = resp.json()
    err = _payload_error_message(payload)
    if err:
        logger.warning("NewsAPI /top-headlines (state query): %s", err)
        if _quota_from_api_message(err):
            return [], "rate_limited"
    else:
        articles = payload.get("articles", [])
        if isinstance(articles, list):
            out = _normalize_articles(articles)
            if len(out) >= 1:
                return out, None

    params2 = {
        "country": "in",
        "category": "general",
        "pageSize": 20,
        "apiKey": api_key,
    }
    resp2 = requests.get(TOP_HEADLINES_ENDPOINT, params=params2, timeout=15)
    resp2.raise_for_status()
    payload2: dict[str, Any] = resp2.json()
    err2 = _payload_error_message(payload2)
    if err2:
        logger.warning("NewsAPI /top-headlines (general IN): %s", err2)
        if _quota_from_api_message(err2):
            return [], "rate_limited"
        return [], None
    art2 = payload2.get("articles", [])
    if isinstance(art2, list):
        return _normalize_articles(art2), None
    return [], None


def _cache_ttl_seconds() -> float:
    return max(60.0, float(os.getenv("NEWS_CACHE_TTL_SECONDS", "900")))


def _merge_dedupe(
    primary: list[dict[str, str]],
    secondary: list[dict[str, str]],
    *,
    limit: int = 24,
) -> list[dict[str, str]]:
    """Merge two article lists; drop duplicate titles (normalized)."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for batch in (primary, secondary):
        for item in batch:
            key = re.sub(r"\W+", "", (item.get("title") or "").lower())[:120]
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(item)
            if len(out) >= limit:
                return out
    return out


def _demo_feed(
    state_name: str,
    *,
    had_api_key: bool,
    quota_hit: bool = False,
    rss_article_count: int = 0,
) -> list[dict[str, str]]:
    """
    Sample headlines so the dashboard always has content.

    NewsAPI: https://newsapi.org/pricing — the free developer plan is limited
    (e.g. not for all production uses; /everything may require paid). If live
    fetch fails or returns nothing, we show this clearly labeled demo feed.
    """
    state = (state_name or "this region").strip()
    rss_ok = rss_article_count > 0
    explain = (
        "[Demo — not live wire] "
        "Public RSS and NewsAPI did not yield usable headlines for this state. "
        "Check your network; RSS needs outbound HTTPS. "
        "Optional: set NEWSAPI_KEY for NewsAPI backup (free tier has limits). "
        "Details: newsapi.org/pricing"
    )
    if quota_hit:
        explain = (
            "[Demo — daily quota] "
            "NewsAPI hit a limit or quota; "
            + ("RSS also returned nothing. " if not rss_ok else "")
            + "See newsapi.org/account. Below is sample content only."
        )
    elif not had_api_key:
        explain = (
            "[Demo — not live wire] "
            + (
                "Public RSS (no API key) did not return headlines — check network or try again later. "
                if not rss_ok
                else "Could not build a full feed from RSS alone. "
            )
            + "Optional: add NEWSAPI_KEY in .env for NewsAPI backup (free tier has limits)."
        )
    elif not rss_ok:
        explain = (
            "[Demo — not live wire] "
            "RSS returned nothing; NewsAPI also returned no articles. "
            "See newsapi.org for plan limits and troubleshooting."
        )

    return [
        {
            "title": explain,
            "source": "Crisis Command",
            "publishedAt": "Info",
            "url": "https://newsapi.org/pricing",
        },
        {
            "title": f"Sample: Community safety bulletin — {state} coordination desk (placeholder)",
            "source": "Demo feed",
            "publishedAt": "Simulated",
            "url": "",
        },
        {
            "title": f"Sample: Traffic and crowd advisory — major corridors in {state} (placeholder)",
            "source": "Demo feed",
            "publishedAt": "Simulated",
            "url": "",
        },
        {
            "title": "Sample: Cyber hygiene reminder — verify forwards before sharing (placeholder)",
            "source": "Demo feed",
            "publishedAt": "Simulated",
            "url": "",
        },
        {
            "title": f"Sample: Local helpline drill — 112 / women’s helpline awareness — {state}",
            "source": "Demo feed",
            "publishedAt": "Simulated",
            "url": "",
        },
        {
            "title": "Sample: NCRB-style stats in this app are placeholders; news cards here are not real wire copy",
            "source": "Demo feed",
            "publishedAt": "Simulated",
            "url": "",
        },
    ]


def fetch_crisis_news(state_name: str) -> list[dict[str, str]]:
    """
    Fetch crisis-related headlines.

    **Primary (no API key):** public RSS via Google News search URLs — no signup quota
    like NewsAPI. Results are best-effort; respect ``NEWS_CACHE_TTL_SECONDS``.

    **Optional backup:** if ``NEWSAPI_KEY`` is set and ``NEWS_ONLY_RSS`` is not enabled,
    NewsAPI is used to supplement when RSS returns fewer than 8 items.

    If everything fails, returns a labeled **demo** feed so the UI is never empty.

    Set ``NEWSAPI_DISABLE_DEMO=1`` to skip the demo (RSS then NewsAPI only; may return []).
    """
    _load_env()
    if os.getenv("NEWSAPI_DISABLE_DEMO", "").strip().lower() in ("1", "true", "yes"):
        from crisis_command.services.rss_news_service import fetch_rss_crisis_news

        rss_only = os.getenv("NEWS_ONLY_RSS", "").strip().lower() in ("1", "true", "yes")
        rss = fetch_rss_crisis_news(state_name)
        if rss:
            return rss[:12]
        if rss_only:
            return []
        articles, _ = _fetch_live_only(state_name)
        return articles

    api_key = os.getenv("NEWSAPI_KEY", "").strip()
    had_key = bool(api_key)
    state = state_name.strip()
    if not state:
        return _demo_feed(state_name, had_api_key=False, rss_article_count=0)

    ck = state.lower()
    now = time.time()
    ttl = _cache_ttl_seconds()
    if ck in _NEWS_CACHE:
        ts, cached = _NEWS_CACHE[ck]
        if now - ts < ttl and cached:
            logger.debug("Using cached news result for %s (age %.0fs)", state, now - ts)
            return cached[:12]

    from crisis_command.services.rss_news_service import fetch_rss_crisis_news

    rss_articles = fetch_rss_crisis_news(state_name, max_total=20)
    only_rss = os.getenv("NEWS_ONLY_RSS", "").strip().lower() in ("1", "true", "yes")
    fail_reason: str | None = None
    api_articles: list[dict[str, str]] = []

    if had_key and not only_rss and len(rss_articles) < 8:
        api_articles, fail_reason = _fetch_live_only(state_name)

    merged = _merge_dedupe(rss_articles, api_articles, limit=24)
    if merged:
        _NEWS_CACHE[ck] = (now, merged)
        return merged[:12]

    logger.info(
        "No RSS/NewsAPI articles; using demo feed for state=%s (rss=%s api_fail=%s)",
        state,
        len(rss_articles),
        fail_reason,
    )
    return _demo_feed(
        state_name,
        had_api_key=had_key,
        quota_hit=(fail_reason == "rate_limited"),
        rss_article_count=len(rss_articles),
    )


def _http_error_kind(exc: requests.HTTPError) -> str | None:
    resp = exc.response
    if resp is None:
        return None
    if resp.status_code == 429:
        return "rate_limited"
    try:
        body: dict[str, Any] = resp.json()
        msg = str(body.get("message", "")).lower()
        code = str(body.get("code", "")).lower()
        if "limit" in msg or "quota" in msg or "maximum" in msg or "rate" in code:
            return "rate_limited"
    except Exception:
        pass
    return None


def _fetch_live_only(state_name: str) -> tuple[list[dict[str, str]], str | None]:
    """
    Try NewsAPI only. Returns (articles, failure_hint).
    failure_hint is e.g. 'rate_limited' when quota / 429.
    """
    _load_env()
    api_key = os.getenv("NEWSAPI_KEY", "").strip()
    if not api_key or not state_name.strip():
        return [], None

    try:
        articles, qerr = _fetch_everything(api_key, state_name)
        if qerr:
            return [], qerr
        if articles:
            return articles[:12], None
    except requests.HTTPError as e:
        kind = _http_error_kind(e)
        logger.warning("NewsAPI HTTP error (everything): %s", e)
        if kind:
            return [], kind
    except Exception as e:
        logger.warning("NewsAPI request failed (everything): %s", e)

    try:
        out, qerr2 = _fetch_top_headlines_india(api_key, state_name)
        if qerr2:
            return [], qerr2
        if out:
            return out[:12], None
    except requests.HTTPError as e:
        kind = _http_error_kind(e)
        logger.warning("NewsAPI HTTP error (top-headlines): %s", e)
        if kind:
            return [], kind
    except Exception as e:
        logger.warning("NewsAPI request failed (top-headlines): %s", e)

    return [], None
