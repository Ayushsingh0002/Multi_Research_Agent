"""
WebSearchService
Priority: Tavily (advanced, raw content) → DuckDuckGo → stub fallback.

Credentials used:
  TAVILY_API_KEY  — set in .env, loaded via Config
  (DuckDuckGo requires no key)
"""

import re
from urllib.parse import urlparse
from duckduckgo_search import DDGS
from backend.utils.config import Config
from backend.utils.logger import logger

# Max characters kept from any single source (prevents token overflow in LLM)
_MAX_CONTENT_CHARS = 4000

if not Config.TAVILY_API_KEY:
    logger.info("TAVILY_API_KEY not set — DuckDuckGo will be used.")


def _clean_text(text: str) -> str:
    """Strip HTML tags, collapse whitespace, remove boilerplate noise."""
    text = re.sub(r"<[^>]+>", " ", text)                    # strip HTML
    text = re.sub(r"\s+", " ", text)                         # collapse whitespace
    text = re.sub(r"(cookie|privacy policy|subscribe).{0,80}", "", text, flags=re.I)
    return text.strip()


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.replace("www.", "")
    except Exception:
        return url


class WebSearchService:
    def __init__(self):
        self._tavily = None
        if Config.TAVILY_API_KEY:
            try:
                from tavily import TavilyClient
                self._tavily = TavilyClient(api_key=Config.TAVILY_API_KEY)
                logger.info("Tavily client initialised with verified API key.")
            except Exception as exc:
                logger.warning(f"Tavily init failed: {exc}. Falling back to DuckDuckGo.")

    # ── Public ───────────────────────────────────────────────────────────────
    def search(self, query: str, max_results: int = None) -> list:
        max_results = max_results or Config.MAX_SEARCH_RESULTS
        logger.info(f"Searching web | max={max_results}")

        results = []
        if self._tavily:
            results = self._tavily_search(query, max_results)
        if not results:
            logger.warning("Tavily returned nothing — using DuckDuckGo.")
            results = self._ddg_search(query, max_results)
        if not results:
            logger.warning("All search providers failed; no sources available.")

        logger.info(f"Search complete — {len(results)} source(s) retrieved.")
        return results

    # ── Tavily ───────────────────────────────────────────────────────────────
    def _tavily_search(self, query: str, max_results: int) -> list:
        try:
            raw = self._tavily.search(
                query=query,
                search_depth="advanced",
                max_results=max_results,
                include_raw_content=True,
                include_answer=True,
            )
        except Exception as exc:
            logger.error(f"Tavily API error: {exc}")
            return []

        out = []

        # Tavily synthesised answer — treated as a high-quality source
        answer = _clean_text(raw.get("answer") or "")
        if answer:
            out.append({
                "title":   "Tavily Synthesised Answer",
                "url":     "https://tavily.com",
                "domain":  "tavily.com",
                "content": answer[:_MAX_CONTENT_CHARS],
                "snippet": answer[:300],
                "author":  "Tavily AI",
                "score":   1.0,
            })

        for r in raw.get("results", []):
            # Prefer raw_content (full page) over the short snippet
            raw_c   = _clean_text(r.get("raw_content") or "")
            short_c = _clean_text(r.get("content")     or "")
            body    = raw_c if len(raw_c) > len(short_c) else short_c
            body    = body[:_MAX_CONTENT_CHARS]
            if not body:
                continue

            url = r.get("url", "#")
            out.append({
                "title":   r.get("title",  "Untitled").strip(),
                "url":     url,
                "domain":  _domain(url),
                "content": body,
                "snippet": body[:300],
                "author":  r.get("author", _domain(url)),
                "score":   float(r.get("score", 0.0)),
            })

        logger.info(f"Tavily: {len(out)} source(s) after formatting.")
        return out

    # ── DuckDuckGo ────────────────────────────────────────────────────────────
    def _ddg_search(self, query: str, max_results: int) -> list:
        out = []
        try:
            with DDGS() as ddgs:
                hits = list(ddgs.text(query, max_results=max_results))
            for r in hits:
                body = _clean_text(r.get("body", r.get("snippet", "")))
                body = body[:_MAX_CONTENT_CHARS]
                if not body:
                    continue
                url = r.get("href", r.get("link", "#"))
                out.append({
                    "title":   r.get("title", "Untitled").strip(),
                    "url":     url,
                    "domain":  _domain(url),
                    "content": body,
                    "snippet": body[:300],
                    "author":  _domain(url),
                    "score":   0.5,
                })
            logger.info(f"DuckDuckGo: {len(out)} source(s).")
        except Exception as exc:
            logger.error(f"DuckDuckGo error: {exc}")
        return out

    # ── Stub ──────────────────────────────────────────────────────────────────
    @staticmethod
    def _stub(query: str) -> list:
        logger.warning("All search providers failed — using stub.")
        return [{
            "title":   f"Research on: {query}",
            "url":     "https://example.com",
            "domain":  "example.com",
            "content": (
                f"No live results available for '{query}'. "
                "This report is generated from the model's internal knowledge."
            ),
            "snippet": "Stub result.",
            "author":  "System",
            "score":   0.0,
        }]
