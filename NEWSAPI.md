# Live news feed (RSS + optional NewsAPI)

## Free headlines without an API key

Crisis Command **first loads public RSS** using **Google News RSS search URLs** (see `crisis_command/services/rss_news_service.py`). That path:

- **Does not require** a NewsAPI account or `NEWSAPI_KEY`
- **Avoids** NewsAPI’s developer **daily request cap** for normal dashboard use
- Is still **best-effort**: you need **outbound HTTPS**, and hosts may **slow or block** abusive traffic (there is **no** universal “unlimited contract” for third-party news data)

So for **personal / school projects**, RSS is usually enough. For **commercial** or high-volume products, use **licensed** feeds or a **paid** news API.

## Optional NewsAPI backup

If you set `NEWSAPI_KEY` in `.env`, the app can **call NewsAPI** when RSS returns **fewer than 8** articles, and **merge** results (deduplicated by title).

NewsAPI’s **free developer** plan is **not** unlimited production news:

- **Daily request cap** (often **1,000/day**). See [newsapi.org/account](https://newsapi.org/account).
- **Free tier** is aimed at **development**; **production** often needs a **paid** plan ([pricing](https://newsapi.org/pricing)).
- Some endpoints (e.g. **`/v2/everything`**) may return **errors or empty** results on free plans.

### RSS-only mode (no NewsAPI calls)

```env
NEWS_ONLY_RSS=1
```

## What Crisis Command does

1. **RSS** for the selected state (India-focused queries), **no key**.
2. If `NEWSAPI_KEY` is set and `NEWS_ONLY_RSS` is **not** `1`, **NewsAPI** may **supplement** when RSS is thin.
3. **Caches** merged results per state (default **15 minutes**; override `NEWS_CACHE_TTL_SECONDS`, e.g. `900`).
4. If nothing works, shows a labeled **demo feed** (and a **quota** message when NewsAPI rate-limits).

To force **no** demo (empty feed if both fail):

`NEWSAPI_DISABLE_DEMO=1`

## Your `.env` (optional)

```env
# Optional — backup only; RSS works without this
NEWSAPI_KEY=your_key_here

# Optional — default 900 (seconds)
# NEWS_CACHE_TTL_SECONDS=900

# Optional — never call NewsAPI
# NEWS_ONLY_RSS=1
```

Restart the app after changing `.env`.
