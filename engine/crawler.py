"""Async website crawler and structured content extractor for SchemaCraft Studio."""

import asyncio
import json
import logging
import re
from collections import deque
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .classifier import classify_page
from .models import (
    AddressInfo,
    AttractionItem,
    BreadcrumbItem,
    CrawlConfig,
    CrawlError,
    CrawlReport,
    FAQItem,
    ImageItem,
    NAPInfo,
    OfferItem,
    PageData,
    PriceItem,
    RatingItem,
    RoomItem,
    SiteProfile,
    VenueItem,
)

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

SKIP_SLUGS = {
    "privacy-policy",
    "privacy",
    "terms-conditions",
    "terms",
    "cookie-policy",
    "cookies",
    "do-not-sell",
    "careers",
    "wp-login",
    "wp-admin",
    "feed",
    "cart",
    "checkout",
    "agents.md",
    "llms.txt",
    "security.txt",
    "ads.txt",
    "humans.txt",
}

ASSET_EXTENSIONS = (
    ".md",
    ".txt",
    ".yaml",
    ".yml",
    ".csv",
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".avif",
    ".svg",
    ".ico",
    ".css",
    ".js",
    ".mjs",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".mp4",
    ".webm",
    ".mp3",
    ".wav",
    ".zip",
    ".gz",
    ".xml",
    ".json",
)

TRACKING_QUERY_PREFIXES = ("utm_", "mtm_", "pk_", "hsa_")
TRACKING_QUERY_KEYS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "yclid",
    "mc_cid",
    "mc_eid",
    "_ga",
    "_gl",
    "ref",
    "referrer",
    "igshid",
    "si",
}

SOCIAL_DOMAINS = (
    "instagram.com/",
    "facebook.com/",
    "linkedin.com/",
    "twitter.com/",
    "x.com/",
    "youtube.com/",
    "tiktok.com/",
    "pinterest.com/",
    "github.com/",
)

US_ADDRESS_RE = re.compile(
    r"(\d{1,6}\s+[A-Za-z0-9.\s'-]{3,50}?(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Pike|Court|Ct|Place|Pl|Square|Sq|Parkway|Pkwy)\.?)"
    r"[,\s]+([A-Za-z.\s'-]{2,35})[,\s]+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)",
    re.I,
)
PHONE_RE = re.compile(r"(?:\+\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s])\d{3,4}[-.\s]\d{1,4}(?:-\d{1,4})?")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SQFT_RE = re.compile(r"(\d[\d,]*)\s*(?:sq\.?\s*ft\.?|square\s+feet)", re.I)
CAP_RE = re.compile(r"(?:up\s+to|capacity\s*(?:of|:)?|seats?)\s*(\d{1,4})\s*(?:guests?|people)?", re.I)
ROOMS_COUNT_RE = re.compile(r"(\d{2,4})\s+(?:luxurious\s+|boutique\s+|guest\s*)?(?:rooms|guestrooms|rooms\s+and\s+suites)", re.I)
STAR_RATING_RE = re.compile(r"(?:star\s*rating[:\s]*(\*{1,5}|\d(?:\.\d)?)|(\d(?:\.\d)?)[-\s]+star\s+(?:hotel|resort|lodging))", re.I)
CIN_RE = re.compile(r"(?:registration\s+number\s*\(?CIN\)?|CIN)\s*[:#]\s*([A-Za-z0-9\-_]{4,40})", re.I)
ROOM_RATES_RE = re.compile(r"(?:room\s+rates?|price\s+range)[:\s]+([$€£৳]\s*\d[\d,]*(?:\s*[-–]\s*[$€£৳]\s*\d[\d,]*)?)", re.I)
CHECKIN_RE = re.compile(r"check[-\s]?in(?:\s+time)?[:\s]+(\d{1,2}(?::\d{2})?\s*(?:AM|PM)?)", re.I)
CHECKOUT_RE = re.compile(r"check[-\s]?out(?:\s+time)?[:\s]+(\d{1,2}(?::\d{2})?\s*(?:AM|PM)?)", re.I)
PRICE_RE = re.compile(
    r"(?:(\$|€|£|৳)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?|\d+(?:\.\d{2})?)"
    r"|\b(USD|EUR|GBP|BDT|CAD|AUD)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{2})?|\d+(?:\.\d{2})?))",
    re.I,
)
RATING_RE = re.compile(
    r"(\d(?:\.\d{1,2})?)\s*(?:/|out\s+of)\s*(\d(?:\.\d{1,2})?)(?:\s*stars?)?"
    r"(?:[^.]{0,40}?\(?(\d[\d,]*)\s+reviews?\)?)?",
    re.I,
)
HOURS_RE = re.compile(
    r"\b(?:Mon(?:day)?|Tue(?:sday)?|Wed(?:nesday)?|Thu(?:rsday)?|Fri(?:day)?|Sat(?:urday)?|Sun(?:day)?|Daily)"
    r"(?:\s*[-–to]+\s*(?:Mon(?:day)?|Tue(?:sday)?|Wed(?:nesday)?|Thu(?:rsday)?|Fri(?:day)?|Sat(?:urday)?|Sun(?:day)?))?"
    r"[:\s]+(?:\d{1,2}(?::\d{2})?\s*(?:AM|PM|am|pm)?\s*[-–to]+\s*\d{1,2}(?::\d{2})?\s*(?:AM|PM|am|pm)|24\s*hours|Closed)",
    re.I,
)

CURRENCY_SYMBOL_MAP = {"$": "USD", "€": "EUR", "£": "GBP", "৳": "BDT"}


def normalize_url(raw: str) -> str:
    """Normalize URL scheme, host casing, trailing slash, fragments, and tracking query parameters."""
    raw = raw.strip()
    if not raw:
        return ""
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if not path.endswith("/") and "." not in path.split("/")[-1]:
        path += "/"

    kept_params: List[Tuple[str, str]] = []
    if parsed.query:
        for k, v in parse_qsl(parsed.query, keep_blank_values=False):
            kl = k.lower()
            if kl in TRACKING_QUERY_KEYS or kl.startswith(TRACKING_QUERY_PREFIXES):
                continue
            kept_params.append((k, v))
        kept_params.sort(key=lambda item: item[0].lower())

    query = urlencode(kept_params, doseq=True)
    return urlunparse((scheme, netloc, path, "", query, ""))


def is_asset_url(url: str) -> bool:
    """Return True if URL points to a non-HTML static asset or blocked utility slug."""
    parsed = urlparse(url)
    path = parsed.path.strip("/").lower()
    if any(path.endswith(ext) for ext in ASSET_EXTENSIONS):
        return True
    if any(slug == part or slug in path for part in path.split("/") for slug in SKIP_SLUGS):
        return True
    return False


def _same_site(url: str, base_url: str) -> bool:
    base_host = urlparse(base_url).netloc.lower().lstrip("www.")
    host = urlparse(url).netloc.lower().lstrip("www.")
    return bool(host) and host == base_host


def _clean_text(s: str) -> str:
    return " ".join((s or "").split()).strip()


def _is_content_image(src: str, alt: str) -> bool:
    low = src.lower()
    if not src or src.startswith("data:"):
        return False
    bad_tokens = ["logo", "icon", "favicon", "preload", "loading", "svg", "spinner", "emoji", "pixel"]
    if any(t in low for t in bad_tokens):
        return False
    if "preload" in alt.lower():
        return False
    return low.endswith((".jpg", ".jpeg", ".png", ".webp", ".avif")) or "uploads/" in low or "storage/" in low or "assets/" in low


def _parse_jsonld_blocks(soup: BeautifulSoup) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    for tag in soup.find_all("script", type="application/ld+json"):
        raw = (tag.string or tag.get_text() or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
            if isinstance(data, list):
                blocks.extend([x for x in data if isinstance(x, dict)])
            elif isinstance(data, dict):
                blocks.append(data)
        except Exception as exc:
            logger.warning("Skipping malformed JSON-LD block: %s", exc)
            continue
    return blocks


def _flatten_graph(blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    nodes: List[Dict[str, Any]] = []
    for b in blocks:
        if isinstance(b.get("@graph"), list):
            nodes.extend([n for n in b["@graph"] if isinstance(n, dict)])
        else:
            nodes.append(b)
    return nodes


class RobotsPolicy:
    """Parsed robots.txt wrapper exposing disallow checks, sitemaps, and crawl delay."""

    def __init__(
        self,
        parser: Optional[RobotFileParser] = None,
        sitemaps: Optional[List[str]] = None,
        crawl_delay: Optional[float] = None,
        user_agent: str = USER_AGENT,
    ) -> None:
        self._parser = parser
        self.sitemaps = sitemaps or []
        self.crawl_delay = crawl_delay
        self.user_agent = user_agent

    def can_fetch(self, url: str) -> bool:
        if self._parser is None:
            return True
        try:
            return self._parser.can_fetch(self.user_agent, url)
        except Exception:
            return True


async def fetch_robots_policy(
    client: httpx.AsyncClient,
    base_url: str,
    user_agent: str = USER_AGENT,
    timeout_s: float = 10.0,
) -> RobotsPolicy:
    """Fetch and parse robots.txt for the target site; fail-open if unavailable."""
    robots_url = urljoin(base_url, "/robots.txt")
    try:
        resp = await client.get(robots_url, timeout=timeout_s, follow_redirects=True)
        if resp.status_code >= 400 or not resp.text.strip():
            return RobotsPolicy(user_agent=user_agent)
        lines = resp.text.splitlines()
        rp = RobotFileParser()
        rp.set_url(robots_url)
        rp.parse(lines)

        sitemaps: List[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped.lower().startswith("sitemap:"):
                sm_url = stripped.split(":", 1)[1].strip()
                if sm_url and sm_url not in sitemaps:
                    sitemaps.append(sm_url)

        delay: Optional[float] = None
        try:
            raw_delay = rp.crawl_delay(user_agent)
            if raw_delay is not None:
                delay = float(raw_delay)
        except Exception:
            delay = None

        return RobotsPolicy(parser=rp, sitemaps=sitemaps, crawl_delay=delay, user_agent=user_agent)
    except Exception as exc:
        logger.info("robots.txt unavailable at %s (%s); proceeding with defaults", robots_url, exc)
        return RobotsPolicy(user_agent=user_agent)


async def _fetch_sitemap_urls(
    client: httpx.AsyncClient,
    base_url: str,
    extra_sitemaps: Optional[List[str]] = None,
    timeout_s: float = 10.0,
    max_urls: int = 200,
) -> List[str]:
    """Discover page URLs from robots.txt Sitemap directives and standard sitemap paths."""
    candidates: List[str] = list(extra_sitemaps or [])
    for sm in ("sitemap_index.xml", "page-sitemap.xml", "sitemap.xml"):
        sm_url = urljoin(base_url, sm)
        if sm_url not in candidates:
            candidates.append(sm_url)

    found: List[str] = []
    seen_sitemaps: Set[str] = set()
    queue: deque[str] = deque(candidates)

    while queue and len(found) < max_urls:
        sm_url = queue.popleft()
        if sm_url in seen_sitemaps:
            continue
        seen_sitemaps.add(sm_url)
        try:
            r = await client.get(sm_url, timeout=timeout_s, follow_redirects=True)
            if r.status_code != 200 or "<loc>" not in r.text:
                continue
            locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text)
            for loc in locs:
                if loc.endswith(".xml") or "sitemap" in loc.lower():
                    if loc not in seen_sitemaps and len(seen_sitemaps) < 15:
                        queue.append(loc)
                else:
                    found.append(loc)
                    if len(found) >= max_urls:
                        break
        except Exception as exc:
            logger.debug("Sitemap fetch failed for %s: %s", sm_url, exc)
            continue
    return found


def _filter_candidate_urls(urls: List[str], base_url: str, max_pages: int) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    base_norm = normalize_url(base_url)
    ordered.append(base_norm)
    seen.add(base_norm.rstrip("/"))

    for u in urls:
        norm = normalize_url(u)
        if not norm or not _same_site(norm, base_url):
            continue
        if is_asset_url(norm):
            continue
        key = norm.rstrip("/")
        if key not in seen:
            seen.add(key)
            ordered.append(norm)
        if len(ordered) >= max_pages:
            break
    return ordered[:max_pages]


def _needs_playwright_fallback(html: str, soup: BeautifulSoup) -> bool:
    """Detect empty client-side SPA shells that benefit from headless browser rendering."""
    text = _clean_text(soup.get_text(" ", strip=True))
    if len(text) >= 140:
        return False
    low = html.lower()
    return any(
        marker in low
        for marker in ('id="root"', 'id="app"', 'id="__next"', "enable javascript", "window.__initial_state__")
    )


async def _fetch_with_playwright(url: str, timeout_s: float, user_agent: str) -> Optional[Tuple[str, str, int]]:
    """Optional headless Playwright fallback for JS-rendered pages."""
    try:
        from playwright.async_api import async_playwright  # type: ignore[import-not-found]
    except ImportError:
        logger.info("Playwright is not installed; skipping JS fallback for %s", url)
        return None

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(user_agent=user_agent)
            page = await context.new_page()
            resp = await page.goto(url, wait_until="networkidle", timeout=int(timeout_s * 1000))
            html = await page.content()
            final_url = page.url or url
            status = resp.status if resp else 200
            await browser.close()
            return html, final_url, status
    except Exception as exc:
        logger.warning("Playwright fallback failed for %s: %s", url, exc)
        return None


async def _fetch_wp_venues(client: httpx.AsyncClient, base_url: str, soup: BeautifulSoup, timeout_s: float = 8.0) -> List[VenueItem]:
    """Fetch WordPress AJAX venue tabs when data-venue-id attributes exist (e.g. Elementor venues)."""
    venue_links = soup.select("a[data-venue-id]")
    if not venue_links:
        return []
    ajax_url = urljoin(base_url, "/wp-admin/admin-ajax.php")
    venues: List[VenueItem] = []
    seen_ids: Set[str] = set()

    async def _one(vid: str, vname: str) -> Optional[VenueItem]:
        try:
            r = await client.post(
                ajax_url,
                data={"action": "load_venue_content", "venue_id": vid},
                timeout=timeout_s,
            )
            if r.status_code != 200:
                return None
            payload = r.json()
            if not payload.get("success"):
                return None
            d = payload.get("data", {})
            desc_soup = BeautifulSoup(d.get("description", ""), "html.parser")
            desc = _clean_text(desc_soup.get_text(" ", strip=True))
            cap_m = CAP_RE.search(desc)
            sq_m = SQFT_RE.search(desc)
            return VenueItem(
                name=vname,
                description=desc,
                image=d.get("image", ""),
                same_as=d.get("check_link", "") or "",
                capacity=int(cap_m.group(1)) if cap_m else None,
                floor_size_sqft=int(sq_m.group(1).replace(",", "")) if sq_m else None,
            )
        except Exception:
            return None

    tasks = []
    for a in venue_links:
        vid = str(a.get("data-venue-id", "")).strip()
        vname = _clean_text(a.get_text())
        if vid and vname and vid not in seen_ids:
            seen_ids.add(vid)
            tasks.append(_one(vid, vname))
    if tasks:
        res = await asyncio.gather(*tasks)
        venues = [v for v in res if v is not None]
    return venues


def _extract_headings(soup: BeautifulSoup) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {"h1": [], "h2": [], "h3": []}
    for tag_name in ("h1", "h2", "h3"):
        seen: Set[str] = set()
        for el in soup.find_all(tag_name):
            txt = _clean_text(el.get_text(" ", strip=True))
            if txt and txt.lower() not in seen:
                seen.add(txt.lower())
                out[tag_name].append(txt)
    return out


def _extract_breadcrumbs(soup: BeautifulSoup, jsonld_nodes: List[Dict[str, Any]], base_url: str) -> List[BreadcrumbItem]:
    crumbs: List[BreadcrumbItem] = []
    seen: Set[str] = set()

    for node in jsonld_nodes:
        ntype = node.get("@type")
        if ntype == "BreadcrumbList" and isinstance(node.get("itemListElement"), list):
            for li in node["itemListElement"]:
                if not isinstance(li, dict):
                    continue
                item_obj = li.get("item")
                if isinstance(item_obj, dict):
                    name = _clean_text(str(item_obj.get("name") or li.get("name") or ""))
                    url = str(item_obj.get("@id") or item_obj.get("url") or "")
                else:
                    name = _clean_text(str(li.get("name") or ""))
                    url = str(item_obj or li.get("url") or "")
                if name and name.lower() not in seen:
                    seen.add(name.lower())
                    crumbs.append(BreadcrumbItem(name=name, url=url))
            if crumbs:
                return crumbs

    selectors = (
        'nav[aria-label*="breadcrumb" i] a, nav[aria-label*="breadcrumb" i] li, nav[aria-label*="breadcrumb" i] span, '
        '.breadcrumb a, .breadcrumb li, .breadcrumb span, .breadcrumbs a, .breadcrumbs li, .breadcrumbs span, '
        '[itemtype*="BreadcrumbList"] [itemprop="name"]'
    )
    for el in soup.select(selectors):
        txt = _clean_text(el.get_text(" ", strip=True))
        if not txt or len(txt) > 80 or txt in ("/", ">", "›", "»"):
            continue
        href = ""
        if el.name == "a" and el.get("href"):
            href = urljoin(base_url, el["href"].strip())
        else:
            a = el.find("a", href=True)
            if a:
                href = urljoin(base_url, a["href"].strip())
        if txt.lower() not in seen:
            seen.add(txt.lower())
            crumbs.append(BreadcrumbItem(name=txt, url=href))
    return crumbs[:12]


def _extract_social_links(soup: BeautifulSoup, jsonld_nodes: List[Dict[str, Any]]) -> List[str]:
    links: List[str] = []
    seen: Set[str] = set()

    for node in jsonld_nodes:
        same_as = node.get("sameAs")
        if isinstance(same_as, list):
            for s in same_as:
                if isinstance(s, str) and s.startswith("http") and s not in seen:
                    seen.add(s)
                    links.append(s)

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        low = href.lower()
        if any(dom in low for dom in SOCIAL_DOMAINS) and href.startswith("http") and href not in seen:
            seen.add(href)
            links.append(href)
    return links[:20]


def _extract_nap(soup: BeautifulSoup, jsonld_nodes: List[Dict[str, Any]], visible_text: str) -> NAPInfo:
    nap = NAPInfo()
    for node in jsonld_nodes:
        if not nap.name and node.get("name"):
            ntype = node.get("@type")
            types = ntype if isinstance(ntype, list) else [ntype]
            if any(t in ("Organization", "LocalBusiness", "Hotel", "Restaurant", "Store") for t in types):
                nap.name = _clean_text(str(node["name"]))
        if not nap.phone and node.get("telephone"):
            nap.phone = _clean_text(str(node["telephone"]))
        if not nap.email and node.get("email"):
            nap.email = _clean_text(str(node["email"]))
        if not nap.address and isinstance(node.get("address"), dict):
            a = node["address"]
            parts = [a.get("streetAddress", ""), a.get("addressLocality", ""), a.get("addressRegion", ""), a.get("postalCode", "")]
            addr = _clean_text(", ".join(p for p in parts if p))
            if addr:
                nap.address = addr

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        low = href.lower()
        if low.startswith("tel:") and not nap.phone:
            nap.phone = href.replace("tel:", "").replace("%20", " ").strip()
        elif low.startswith("mailto:") and not nap.email:
            nap.email = href.replace("mailto:", "").split("?")[0].strip()

    if not nap.address:
        addr_el = soup.find("address") or soup.select_one('[itemprop="address"]')
        if addr_el:
            cand = _clean_text(addr_el.get_text(" ", strip=True))
            if 10 <= len(cand) <= 180:
                nap.address = cand
    if not nap.address:
        m = US_ADDRESS_RE.search(visible_text)
        if m:
            nap.address = _clean_text(m.group(0))
    if not nap.phone:
        pm = PHONE_RE.search(visible_text)
        if pm:
            nap.phone = pm.group(0)
    if not nap.email:
        em = EMAIL_RE.search(visible_text)
        if em:
            nap.email = em.group(0)
    return nap


def _extract_prices(jsonld_nodes: List[Dict[str, Any]], visible_text: str) -> List[PriceItem]:
    prices: List[PriceItem] = []
    seen: Set[str] = set()

    for node in jsonld_nodes:
        offers = node.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        for off in offer_list:
            if not isinstance(off, dict):
                continue
            raw_p = off.get("price")
            curr = str(off.get("priceCurrency") or "")
            if raw_p is not None:
                try:
                    amt = float(str(raw_p).replace(",", ""))
                    raw_txt = f"{curr} {raw_p}".strip()
                    if raw_txt not in seen:
                        seen.add(raw_txt)
                        prices.append(PriceItem(amount=amt, currency=curr, raw_text=raw_txt, context="jsonld_offer"))
                except ValueError:
                    pass

    for m in PRICE_RE.finditer(visible_text):
        sym, sym_amt, code, code_amt = m.groups()
        curr = CURRENCY_SYMBOL_MAP.get(sym or "", (code or "").upper())
        amt_str = sym_amt or code_amt or ""
        try:
            amt = float(amt_str.replace(",", ""))
        except ValueError:
            continue
        raw_txt = _clean_text(m.group(0))
        start = max(0, m.start() - 30)
        end = min(len(visible_text), m.end() + 30)
        ctx = _clean_text(visible_text[start:end])
        if raw_txt not in seen:
            seen.add(raw_txt)
            prices.append(PriceItem(amount=amt, currency=curr, raw_text=raw_txt, context=ctx))
        if len(prices) >= 20:
            break
    return prices


def _extract_ratings(soup: BeautifulSoup, jsonld_nodes: List[Dict[str, Any]], visible_text: str) -> List[RatingItem]:
    ratings: List[RatingItem] = []
    seen: Set[str] = set()

    for node in jsonld_nodes:
        agg = node.get("aggregateRating")
        if isinstance(agg, dict) and agg.get("ratingValue") is not None:
            try:
                val = float(agg["ratingValue"])
                best = float(agg.get("bestRating") or 5.0)
                cnt = int(agg["reviewCount"]) if agg.get("reviewCount") is not None else None
                key = f"{val}/{best}/{cnt}"
                if key not in seen:
                    seen.add(key)
                    ratings.append(RatingItem(rating_value=val, best_rating=best, review_count=cnt, raw_text=f"{val}/{best}"))
            except (TypeError, ValueError):
                pass

    for m in RATING_RE.finditer(visible_text):
        try:
            val = float(m.group(1))
            best = float(m.group(2))
            if best <= 0 or val > best or best > 10:
                continue
            cnt = int(m.group(3).replace(",", "")) if m.group(3) else None
            key = f"{val}/{best}/{cnt}"
            if key not in seen:
                seen.add(key)
                ratings.append(RatingItem(rating_value=val, best_rating=best, review_count=cnt, raw_text=_clean_text(m.group(0))))
        except (TypeError, ValueError):
            continue
        if len(ratings) >= 10:
            break
    return ratings


def _extract_hours(soup: BeautifulSoup, jsonld_nodes: List[Dict[str, Any]], visible_text: str) -> List[str]:
    hours: List[str] = []
    seen: Set[str] = set()

    for node in jsonld_nodes:
        oh = node.get("openingHours")
        if isinstance(oh, str) and oh.strip() and oh not in seen:
            seen.add(oh)
            hours.append(oh.strip())
        elif isinstance(oh, list):
            for entry in oh:
                if isinstance(entry, str) and entry.strip() and entry not in seen:
                    seen.add(entry)
                    hours.append(entry.strip())

    for el in soup.select('[itemprop="openingHours"], .opening-hours, .hours'):
        txt = _clean_text(el.get_text(" ", strip=True))
        if txt and len(txt) <= 120 and txt not in seen:
            seen.add(txt)
            hours.append(txt)

    for m in HOURS_RE.finditer(visible_text):
        txt = _clean_text(m.group(0))
        if txt not in seen:
            seen.add(txt)
            hours.append(txt)
        if len(hours) >= 14:
            break
    return hours


def _extract_faqs(soup: BeautifulSoup, jsonld_nodes: List[Dict[str, Any]]) -> List[FAQItem]:
    faqs: List[FAQItem] = []
    seen_q: Set[str] = set()

    # 1. Harvest existing FAQPage JSON-LD
    for node in jsonld_nodes:
        if node.get("@type") == "FAQPage" and isinstance(node.get("mainEntity"), list):
            for q in node["mainEntity"]:
                if isinstance(q, dict) and q.get("name"):
                    qtext = _clean_text(q["name"])
                    ans = q.get("acceptedAnswer", {})
                    atext = _clean_text(ans.get("text", "")) if isinstance(ans, dict) else ""
                    if qtext and atext and qtext.lower() not in seen_q:
                        seen_q.add(qtext.lower())
                        faqs.append(FAQItem(question=qtext, answer=atext))

    # 2. Harvest <details><summary> blocks
    for det in soup.find_all("details"):
        summ = det.find("summary")
        if not summ:
            continue
        qtext = _clean_text(summ.get_text(" ", strip=True))
        body_parts = []
        for child in det.children:
            if child is summ:
                continue
            txt = _clean_text(getattr(child, "get_text", lambda *a, **kw: str(child))(" ", strip=True) if hasattr(child, "get_text") else str(child))
            if txt:
                body_parts.append(txt)
        atext = _clean_text(" ".join(body_parts))
        if qtext and atext and len(atext) > 10 and qtext.lower() not in seen_q:
            seen_q.add(qtext.lower())
            faqs.append(FAQItem(question=qtext, answer=atext[:800]))

    # 3. Harvest <dt>/<dd> definition lists
    for dt in soup.find_all("dt"):
        qtext = _clean_text(dt.get_text(" ", strip=True))
        dd = dt.find_next_sibling("dd")
        atext = _clean_text(dd.get_text(" ", strip=True)) if dd else ""
        if qtext and atext and len(atext) > 15 and qtext.lower() not in seen_q:
            seen_q.add(qtext.lower())
            faqs.append(FAQItem(question=qtext, answer=atext))

    # 4. Elementor / accordion items or headings ending in ?
    for acc_title in soup.select(".elementor-tab-title, .accordion-title, h2, h3, h4, summary"):
        qtext = _clean_text(acc_title.get_text(" ", strip=True))
        if not qtext.endswith("?") or len(qtext) < 10 or len(qtext) > 180:
            continue
        if qtext.lower() in seen_q:
            continue
        parent = acc_title.parent
        atext = ""
        if parent:
            content_el = parent.select_one(".elementor-tab-content, .accordion-content")
            if content_el and content_el is not acc_title:
                atext = _clean_text(content_el.get_text(" ", strip=True))
        if not atext:
            nxt = acc_title.find_next_sibling(["div", "p", "ul"])
            if nxt:
                atext = _clean_text(nxt.get_text(" ", strip=True))
        if atext and len(atext) > 15:
            seen_q.add(qtext.lower())
            faqs.append(FAQItem(question=qtext, answer=atext[:800]))

    return faqs[:20]


def _extract_attractions(jsonld_nodes: List[Dict[str, Any]], soup: BeautifulSoup) -> List[AttractionItem]:
    items: List[AttractionItem] = []
    seen: Set[str] = set()
    for node in jsonld_nodes:
        if node.get("@type") == "ItemList" and isinstance(node.get("itemListElement"), list):
            for li in node["itemListElement"]:
                inner = li.get("item") if isinstance(li, dict) else None
                if isinstance(inner, dict) and inner.get("@type") == "TouristAttraction":
                    name = _clean_text(inner.get("name", ""))
                    if name and name.lower() not in seen:
                        seen.add(name.lower())
                        tt = inner.get("touristType", [])
                        if isinstance(tt, str):
                            tt = [tt]
                        items.append(AttractionItem(
                            name=name,
                            description=_clean_text(inner.get("description", "")),
                            address=inner.get("address") if isinstance(inner.get("address"), dict) else None,
                            geo=inner.get("geo") if isinstance(inner.get("geo"), dict) else None,
                            url=inner.get("tourBookingPage") or inner.get("sameAs") or inner.get("url") or "",
                            is_free=inner.get("isAccessibleForFree"),
                            tourist_types=tt,
                        ))
    if not items:
        body_text = _clean_text(soup.get_text(" ", strip=True))
        for m in re.finditer(r"([A-Z][A-Za-z0-9&'\-\s]{3,45})\s+(?:\(([^)]+)\)|–|-)\s+([^.]{20,180}\.)", body_text):
            name = _clean_text(m.group(1))
            if name.lower() not in seen and len(name.split()) <= 6:
                seen.add(name.lower())
                items.append(AttractionItem(name=name, description=_clean_text(m.group(3))))
                if len(items) >= 12:
                    break
    return items


def _extract_rooms_or_offers(soup: BeautifulSoup, page_type: str, base_url: str) -> Tuple[List[RoomItem], List[OfferItem]]:
    rooms: List[RoomItem] = []
    offers: List[OfferItem] = []
    seen: Set[str] = set()

    for heading in soup.find_all(["h2", "h3"]):
        name = _clean_text(heading.get_text(" ", strip=True))
        if not name or len(name) > 85 or name.endswith("?"):
            continue
        low = name.lower()
        if any(skip in low for skip in ("stay in touch", "contact", "request for proposal", "menu", "information", "beauty at", "adventure at")):
            continue
        desc_parts: List[str] = []
        sib = heading.find_next_sibling()
        steps = 0
        while sib and steps < 4 and sib.name not in ("h1", "h2", "h3"):
            if sib.name in ("p", "div"):
                t = _clean_text(sib.get_text(" ", strip=True))
                if t and len(t) > 25 and "sign up" not in t.lower():
                    desc_parts.append(t)
                    break
            sib = sib.find_next_sibling()
            steps += 1
        desc = " ".join(desc_parts)
        if not desc or low in seen:
            continue

        if page_type == "rooms" and any(k in f"{low} {desc.lower()}" for k in ("room", "suite", "king", "queen", "double", "bed", "studio", "balcony")):
            seen.add(low)
            sq_m = SQFT_RE.search(desc)
            occ_m = re.search(r"(?:up to|sleeps)\s*(\d)", desc, re.I)
            bed = ""
            for b in ("King Bed", "Queen Bed", "Two Queen Beds", "Two Double Beds", "Double Beds", "King", "Queen"):
                if b.lower() in f"{low} {desc.lower()}":
                    bed = b
                    break
            rooms.append(RoomItem(
                name=name,
                description=desc[:400],
                bed=bed,
                floor_size_sqft=int(sq_m.group(1).replace(",", "")) if sq_m else None,
                occupancy=int(occ_m.group(1)) if occ_m else None,
                is_suite="suite" in low,
            ))
        elif page_type == "offers" and len(desc) > 30:
            seen.add(low)
            offers.append(OfferItem(name=name, description=desc[:400], url=base_url))

    return rooms[:16], offers[:16]


def _extract_internal_links(soup: BeautifulSoup, page_url: str, base_url: str) -> List[str]:
    links: List[str] = []
    seen: Set[str] = set()
    for a in soup.find_all("a", href=True):
        raw_href = a["href"].strip()
        if not raw_href or raw_href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        joined = urljoin(page_url, raw_href)
        norm = normalize_url(joined)
        if not norm or not _same_site(norm, base_url) or is_asset_url(norm):
            continue
        key = norm.rstrip("/")
        if key not in seen:
            seen.add(key)
            links.append(norm)
    return links


def _extract_rich_metadata(
    soup: BeautifulSoup,
    jsonld_nodes: List[Dict[str, Any]],
    visible_text: str,
    title: str,
    base_url: str,
    og_image: str,
) -> Dict[str, Any]:
    """Extract author, dates, language, SKU/GTIN/brand/availability, and videos without fabrication."""
    html_tag = soup.find("html")
    in_language = _clean_text(html_tag.get("lang", "")) if html_tag else ""
    if not in_language:
        in_language = "en-US"

    author_name = ""
    date_published = ""
    date_modified = ""
    brand_name = ""
    sku = ""
    gtin = ""
    mpn = ""
    category = ""
    keywords: List[str] = []
    availability = ""
    og_video = ""

    for m in soup.find_all("meta"):
        k = (m.get("name") or m.get("property") or m.get("itemprop") or "").lower()
        val = _clean_text(m.get("content", ""))
        if not val:
            continue
        if k in ("author", "article:author", "parsely-author") and not author_name:
            author_name = val
        elif k in ("article:published_time", "publishdate", "datepublished", "date") and not date_published:
            date_published = val
        elif k in ("article:modified_time", "datemodified", "lastmod") and not date_modified:
            date_modified = val
        elif k in ("product:brand", "brand") and not brand_name:
            brand_name = val
        elif k in ("product:retailer_item_id", "sku") and not sku:
            sku = val
        elif k in ("product:availability", "availability") and not availability:
            availability = val
        elif k in ("product:category", "article:section") and not category:
            category = val
        elif k == "keywords" and not keywords:
            keywords = [_clean_text(x) for x in val.split(",") if _clean_text(x)][:12]
        elif k in ("og:video", "og:video:url", "og:video:secure_url") and not og_video:
            og_video = val

    # Check <time datetime="..."> and rel="author" / class="author"
    if not date_published:
        t_pub = soup.find("time", attrs={"itemprop": "datePublished"}) or soup.find("time", datetime=True)
        if t_pub and t_pub.get("datetime"):
            date_published = _clean_text(t_pub.get("datetime", ""))
    if not date_modified:
        t_mod = soup.find("time", attrs={"itemprop": "dateModified"})
        if t_mod and t_mod.get("datetime"):
            date_modified = _clean_text(t_mod.get("datetime", ""))
    if not author_name:
        a_tag = (
            soup.find(attrs={"rel": "author"})
            or soup.find(attrs={"itemprop": "author"})
            or soup.find(class_=re.compile(r"\b(author-name|byline|post-author)\b", re.I))
        )
        if a_tag:
            cand = _clean_text(a_tag.get_text(" ", strip=True))
            cand = re.sub(r"^by\s+", "", cand, flags=re.I).strip()
            if 2 <= len(cand) <= 60:
                author_name = cand

    # Check existing JSON-LD for factual product/article metadata
    for n in jsonld_nodes:
        if not date_published and isinstance(n.get("datePublished"), str):
            date_published = _clean_text(n["datePublished"])
        if not date_modified and isinstance(n.get("dateModified"), str):
            date_modified = _clean_text(n["dateModified"])
        if not author_name and n.get("author"):
            a = n["author"][0] if isinstance(n["author"], list) else n["author"]
            if isinstance(a, dict) and a.get("name"):
                author_name = _clean_text(str(a["name"]))
            elif isinstance(a, str):
                author_name = _clean_text(a)
        if not sku and isinstance(n.get("sku"), str):
            sku = _clean_text(n["sku"])
        if not gtin:
            for gk in ("gtin", "gtin13", "gtin14", "gtin12", "gtin8"):
                if isinstance(n.get(gk), str) and n[gk].strip():
                    gtin = _clean_text(n[gk])
                    break
        if not brand_name and n.get("brand"):
            b = n["brand"]
            brand_name = _clean_text(b.get("name", "")) if isinstance(b, dict) else _clean_text(str(b))
        if not mpn and isinstance(n.get("mpn"), str):
            mpn = _clean_text(n["mpn"])
        if not category and isinstance(n.get("category"), str):
            category = _clean_text(n["category"])
        elif not category and isinstance(n.get("articleSection"), str):
            category = _clean_text(n["articleSection"])

    # Regex fallbacks in visible text for explicit SKU / GTIN / MPN / Stock markers
    if not sku:
        m_sku = re.search(r"\bSKU\s*[:#]\s*([A-Za-z0-9._-]{3,32})", visible_text, re.I)
        if m_sku:
            sku = m_sku.group(1)
    if not mpn:
        m_mpn = re.search(r"\bMPN\s*[:#]\s*([A-Za-z0-9._-]{3,32})", visible_text, re.I)
        if m_mpn:
            mpn = m_mpn.group(1)
    if not gtin:
        m_gtin = re.search(r"\b(?:GTIN|UPC|EAN)\s*[:#]?\s*(\d{8,14})\b", visible_text, re.I)
        if m_gtin:
            gtin = m_gtin.group(1)
    if not brand_name:
        m_brand = re.search(
            r"\bBrand\s*:\s*([A-Z][A-Za-z0-9 &'-]{1,40}?)(?=\s*(?:[·|•,\n]|Price\b|In\s+Stock\b|SKU\b|GTIN\b|$))",
            visible_text,
        )
        if m_brand:
            brand_name = m_brand.group(1).strip()

    low_vis = visible_text.lower()
    if not availability:
        if "in stock" in low_vis or "instock" in low_vis:
            availability = "https://schema.org/InStock"
        elif "out of stock" in low_vis or "sold out" in low_vis:
            availability = "https://schema.org/OutOfStock"
        elif "preorder" in low_vis or "pre-order" in low_vis:
            availability = "https://schema.org/PreOrder"
    elif not availability.startswith("http"):
        if "in stock" in availability.lower() or availability.lower() == "instock":
            availability = "https://schema.org/InStock"
        elif "out of stock" in availability.lower():
            availability = "https://schema.org/OutOfStock"

    videos: List[Dict[str, str]] = []
    seen_vid: Set[str] = set()
    for n in jsonld_nodes:
        if n.get("@type") == "VideoObject":
            c_url = str(n.get("contentUrl") or n.get("embedUrl") or "")
            if c_url and c_url not in seen_vid:
                seen_vid.add(c_url)
                thumb = n.get("thumbnailUrl")
                if isinstance(thumb, list) and thumb:
                    thumb = str(thumb[0])
                videos.append({
                    "name": _clean_text(str(n.get("name") or title or "Video")),
                    "description": _clean_text(str(n.get("description") or "")),
                    "content_url": c_url,
                    "thumbnail_url": str(thumb or og_image or ""),
                    "upload_date": _clean_text(str(n.get("uploadDate") or date_published or "")),
                })
    for vtag in soup.find_all("video"):
        src = (vtag.get("src") or "").strip()
        if not src:
            src_child = vtag.find("source")
            src = (src_child.get("src") or "").strip() if src_child else ""
        if src:
            abs_src = urljoin(base_url, src)
            if abs_src not in seen_vid:
                seen_vid.add(abs_src)
                poster = (vtag.get("poster") or "").strip()
                videos.append({
                    "name": _clean_text(title or "Video"),
                    "description": "",
                    "content_url": abs_src,
                    "thumbnail_url": urljoin(base_url, poster) if poster else og_image,
                    "upload_date": date_published,
                })
    if og_video and og_video not in seen_vid:
        videos.append({
            "name": _clean_text(title or "Featured Video"),
            "description": "",
            "content_url": og_video,
            "thumbnail_url": og_image,
            "upload_date": date_published,
        })

    return {
        "in_language": in_language,
        "author_name": author_name,
        "date_published": date_published,
        "date_modified": date_modified,
        "brand_name": brand_name,
        "sku": sku,
        "gtin": gtin,
        "mpn": mpn,
        "category": category,
        "keywords": keywords,
        "availability": availability,
        "videos": videos[:8],
    }


def extract_page_data(
    html: str,
    requested_url: str,
    base_url: str,
    *,
    final_url: Optional[str] = None,
    depth: int = 0,
    fetch_method: str = "httpx",
    status_code: int = 200,
    venues: Optional[List[VenueItem]] = None,
) -> PageData:
    """Parse raw HTML into a typed PageData object with all Phase 1 signals."""
    soup = BeautifulSoup(html, "lxml")
    resolved_final = final_url or requested_url

    canon_tag = soup.find("link", rel="canonical")
    canonical_url = (
        normalize_url(urljoin(resolved_final, canon_tag["href"]))
        if canon_tag and canon_tag.get("href")
        else normalize_url(resolved_final)
    )
    req_norm = normalize_url(requested_url)
    redirected_from = requested_url if req_norm.rstrip("/") != canonical_url.rstrip("/") else None

    title = _clean_text(soup.title.string) if soup.title and soup.title.string else ""
    meta_desc = ""
    og_image = ""
    for m in soup.find_all("meta"):
        k = (m.get("name") or m.get("property") or "").lower()
        if k == "description" and not meta_desc:
            meta_desc = _clean_text(m.get("content", ""))
        elif k == "og:description" and not meta_desc:
            meta_desc = _clean_text(m.get("content", ""))
        elif k == "og:image" and not og_image:
            og_image = _clean_text(m.get("content", ""))

    headings = _extract_headings(soup)
    h1 = headings["h1"][0] if headings["h1"] else ""

    raw_jsonld = _parse_jsonld_blocks(soup)
    jsonld_nodes = _flatten_graph(raw_jsonld)

    og_w: Optional[int] = None
    og_h: Optional[int] = None
    og_cap = ""
    for n in jsonld_nodes:
        if n.get("@type") == "ImageObject" and "primaryimage" in str(n.get("@id", "")).lower():
            og_image = n.get("url") or n.get("contentUrl") or og_image
            og_w = n.get("width") if isinstance(n.get("width"), int) else None
            og_h = n.get("height") if isinstance(n.get("height"), int) else None
            og_cap = _clean_text(n.get("caption", ""))

    page_type, tab_title = classify_page(canonical_url, base_url, title, h1)

    images: List[ImageItem] = []
    seen_imgs: Set[str] = set()
    for img in soup.find_all("img"):
        src = (img.get("src") or img.get("data-src") or img.get("data-lazy-src") or "").strip()
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            src = urljoin(base_url, src)
        alt = _clean_text(img.get("alt", ""))
        if _is_content_image(src, alt) and src not in seen_imgs:
            seen_imgs.add(src)
            clean_name = alt.split(" - ")[0].strip() if alt else src.split("/")[-1].rsplit(".", 1)[0].replace("-", " ")
            images.append(ImageItem(url=src, name=clean_name[:100], caption=alt or clean_name))

    soup_clean = BeautifulSoup(html, "lxml")
    for bad in soup_clean(["script", "style", "noscript", "svg", "nav", "footer"]):
        bad.decompose()
    visible_text = _clean_text(soup_clean.get_text(" ", strip=True))
    paragraphs: List[str] = []
    for p in soup_clean.find_all("p"):
        t = _clean_text(p.get_text(" ", strip=True))
        if len(t) > 25 and not any(skip in t.lower() for skip in ("privacy policy", "unsubscribe", "accessibility toolbar")):
            paragraphs.append(t)
    list_items = [
        _clean_text(li.get_text(" ", strip=True))
        for li in soup_clean.find_all("li")
        if 3 < len(_clean_text(li.get_text(" ", strip=True))) < 220
        and _clean_text(li.get_text(" ", strip=True)).lower() != "bullet"
    ]

    breadcrumbs = _extract_breadcrumbs(soup, jsonld_nodes, base_url)
    social_links = _extract_social_links(soup, jsonld_nodes)
    nap = _extract_nap(soup, jsonld_nodes, _clean_text(soup.get_text(" ", strip=True)))
    faqs = _extract_faqs(soup, jsonld_nodes)
    prices = _extract_prices(jsonld_nodes, visible_text)
    ratings = _extract_ratings(soup, jsonld_nodes, visible_text)
    hours = _extract_hours(soup, jsonld_nodes, _clean_text(soup.get_text(" ", strip=True)))
    attractions = _extract_attractions(jsonld_nodes, soup_clean) if page_type == "explore" else []
    rooms, offers = _extract_rooms_or_offers(soup_clean, page_type, canonical_url)
    rich_meta = _extract_rich_metadata(soup, jsonld_nodes, visible_text, title, base_url, og_image)
    resolved_cat = rich_meta["category"] or (
        breadcrumbs[-2].name if len(breadcrumbs) >= 3 else (breadcrumbs[-1].name if len(breadcrumbs) == 2 else "")
    )
    collection_links: List[Dict[str, str]] = []
    if page_type in ("category", "product", "gallery", "explore"):
        seen_cl: Set[str] = set()
        for a in soup_clean.find_all("a", href=True):
            href = urljoin(base_url, a["href"].strip())
            if not _same_site(href, base_url):
                continue
            norm_h = normalize_url(href)
            if norm_h == canonical_url or norm_h in seen_cl or is_asset_url(norm_h):
                continue
            low_h = norm_h.lower()
            if any(seg in low_h for seg in ("/products/", "/product/", "/items/", "/collections/", "/rooms/", "/services/")):
                txt = _clean_text(a.get_text(" ", strip=True))
                if 3 <= len(txt) <= 90:
                    seen_cl.add(norm_h)
                    collection_links.append({"name": txt, "url": norm_h})
            if len(collection_links) >= 12:
                break

    return PageData(
        requested_url=requested_url,
        canonical_url=canonical_url,
        redirected_from=redirected_from,
        depth=depth,
        fetch_method=fetch_method,
        status_code=status_code,
        in_language=rich_meta["in_language"],
        page_type=page_type,
        tab_title=tab_title,
        title=title,
        meta_description=meta_desc,
        h1=h1,
        headings=headings,
        breadcrumbs=breadcrumbs,
        og_image=og_image,
        og_image_width=og_w,
        og_image_height=og_h,
        og_image_caption=og_cap,
        author_name=rich_meta["author_name"],
        date_published=rich_meta["date_published"],
        date_modified=rich_meta["date_modified"],
        brand_name=rich_meta["brand_name"],
        sku=rich_meta["sku"],
        gtin=rich_meta["gtin"],
        mpn=rich_meta["mpn"],
        category=resolved_cat,
        keywords=rich_meta["keywords"],
        availability=rich_meta["availability"],
        videos=rich_meta["videos"],
        collection_links=collection_links,
        paragraphs=paragraphs[:25],
        list_items=list_items[:40],
        visible_text=visible_text[:8000],
        nap=nap,
        social_links=social_links,
        faqs=faqs,
        images=images[:40],
        prices=prices,
        ratings=ratings,
        hours=hours,
        venues=venues or [],
        rooms=rooms,
        offers=offers,
        attractions=attractions,
        existing_jsonld=raw_jsonld,
    )


async def fetch_and_extract_page(
    client: httpx.AsyncClient,
    url: str,
    base_url: str,
    *,
    depth: int = 0,
    timeout_s: float = 15.0,
    use_playwright_fallback: bool = False,
    user_agent: str = USER_AGENT,
    errors: Optional[List[CrawlError]] = None,
) -> Optional[PageData]:
    """Fetch a single URL (with optional Playwright fallback) and extract PageData; never crashes."""
    try:
        resp = await client.get(url, follow_redirects=True, timeout=timeout_s)
        if resp.status_code >= 400:
            msg = f"HTTP {resp.status_code}"
            logger.warning("Failed to fetch %s: %s", url, msg)
            if errors is not None:
                errors.append(CrawlError(url=url, stage="fetch", error=msg))
            return None
        html = resp.text
        final_url = str(resp.url)
        status_code = resp.status_code
        fetch_method = "httpx"
    except Exception as exc:
        logger.warning("Error fetching %s: %s", url, exc)
        if errors is not None:
            errors.append(CrawlError(url=url, stage="fetch", error=str(exc)))
        return None

    try:
        soup = BeautifulSoup(html, "lxml")
        if use_playwright_fallback and _needs_playwright_fallback(html, soup):
            pw = await _fetch_with_playwright(url, timeout_s=timeout_s, user_agent=user_agent)
            if pw is not None:
                html, final_url, status_code = pw
                fetch_method = "playwright"
                soup = BeautifulSoup(html, "lxml")

        canon_tag = soup.find("link", rel="canonical")
        canon = (
            normalize_url(urljoin(final_url, canon_tag["href"]))
            if canon_tag and canon_tag.get("href")
            else normalize_url(final_url)
        )
        ptype, _ = classify_page(canon, base_url, _clean_text(soup.title.string) if soup.title and soup.title.string else "", "")
        venues = await _fetch_wp_venues(client, base_url, soup, timeout_s=timeout_s) if ptype in ("private_events", "weddings") else []

        return extract_page_data(
            html,
            url,
            base_url,
            final_url=final_url,
            depth=depth,
            fetch_method=fetch_method,
            status_code=status_code,
            venues=venues,
        )
    except Exception as exc:
        logger.warning("Error parsing %s: %s", url, exc)
        if errors is not None:
            errors.append(CrawlError(url=url, stage="parse", error=str(exc)))
        return None


def build_site_profile(base_url: str, pages: List[PageData], raw_home_html: str = "") -> SiteProfile:
    """Synthesize a unified SiteProfile from all crawled pages."""
    profile = SiteProfile(base_url=base_url)
    home = next((p for p in pages if p.page_type == "home"), pages[0] if pages else None)

    all_nodes: List[Dict[str, Any]] = []
    for p in pages:
        all_nodes.extend(_flatten_graph(p.existing_jsonld))

    explicit_entity = False
    for n in all_nodes:
        ntype = n.get("@type")
        types = ntype if isinstance(ntype, list) else [ntype]
        if any(t in ("Hotel", "Restaurant", "LodgingBusiness", "LocalBusiness", "Store", "OnlineStore", "Organization") for t in types):
            if not profile.site_name and n.get("name"):
                profile.site_name = _clean_text(str(n["name"]))
            if "Hotel" in types or "LodgingBusiness" in types:
                profile.entity_type = "Hotel"
                explicit_entity = True
            elif "Restaurant" in types or "FoodEstablishment" in types:
                profile.entity_type = "Restaurant"
                explicit_entity = True
            elif "Store" in types or "OnlineStore" in types:
                profile.entity_type = "Store"
                explicit_entity = True
            if not profile.description and n.get("description"):
                profile.description = _clean_text(str(n["description"]))
            if not profile.telephone and n.get("telephone"):
                profile.telephone = str(n["telephone"])
            if not profile.email and n.get("email"):
                profile.email = str(n["email"])
            if not profile.logo:
                lg = n.get("logo")
                profile.logo = lg.get("url", "") if isinstance(lg, dict) else (lg or "")
            if isinstance(n.get("sameAs"), list):
                for s in n["sameAs"]:
                    if isinstance(s, str) and s not in profile.same_as:
                        profile.same_as.append(s)
            if isinstance(n.get("address"), dict):
                a = n["address"]
                profile.address = AddressInfo(
                    street=a.get("streetAddress", profile.address.street),
                    city=a.get("addressLocality", profile.address.city),
                    region=a.get("addressRegion", profile.address.region),
                    postal_code=a.get("postalCode", profile.address.postal_code),
                    country=a.get("addressCountry", "US"),
                )
            if isinstance(n.get("geo"), dict) and not profile.geo:
                try:
                    profile.geo = {
                        "latitude": float(n["geo"]["latitude"]),
                        "longitude": float(n["geo"]["longitude"]),
                    }
                except Exception:
                    pass

    for p in pages:
        if not profile.telephone and p.nap.phone:
            profile.telephone = p.nap.phone
        if not profile.email and p.nap.email:
            profile.email = p.nap.email
        for s in p.social_links:
            if s not in profile.same_as:
                profile.same_as.append(s)

    if home:
        if not profile.site_name:
            if " - " in home.title:
                profile.site_name = home.title.split(" - ")[-1].strip()
            elif " | " in home.title:
                profile.site_name = home.title.split(" | ")[-1].strip()
            else:
                profile.site_name = urlparse(base_url).netloc.split(".")[0].title()
        if not profile.description:
            profile.description = home.meta_description or (home.paragraphs[0] if home.paragraphs else "")
        for img in home.images[:4]:
            if img.url not in profile.hero_images:
                profile.hero_images.append(img.url)
        if home.og_image and home.og_image not in profile.hero_images:
            profile.hero_images.insert(0, home.og_image)

    if raw_home_html:
        soup = BeautifulSoup(raw_home_html, "lxml")
        if not profile.logo:
            for img in soup.find_all("img"):
                src = img.get("src") or ""
                alt = (img.get("alt") or "").lower()
                if "logo" in src.lower() or "logo" in alt:
                    profile.logo = urljoin(base_url, src)
                    break

        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            low = href.lower()
            if low.startswith("tel:") and not profile.telephone:
                profile.telephone = href.replace("tel:", "").replace("%20", " ").strip()
            elif low.startswith("mailto:"):
                addr = href.replace("mailto:", "").split("?")[0].strip()
                if any(k in addr.lower() for k in ("rfp", "sales", "event")):
                    profile.sales_email = profile.sales_email or addr
                else:
                    profile.email = profile.email or addr
            elif "maps.app.goo.gl" in low or "maps.google.com" in low:
                profile.has_map = profile.has_map or href
            elif any(s in low for s in SOCIAL_DOMAINS):
                if href not in profile.same_as:
                    profile.same_as.append(href)
            elif any(b in low for b in ("hyatt.com/shop/rooms", "hyatt.com/hyattsearch", "reservations.", "book", "synxis", "be.synxis")):
                if not profile.booking_url and low.startswith("http"):
                    profile.booking_url = href.split("?")[0] if "hyattsearch" not in low else href
            elif any(d in low for d in ("opentable.com", "resy.com", "exploretock.com")):
                profile.dining_reservation_url = profile.dining_reservation_url or href

        full_text = _clean_text(soup.get_text(" ", strip=True))
        if not profile.address.street:
            m = US_ADDRESS_RE.search(full_text)
            if m:
                profile.address = AddressInfo(
                    street=_clean_text(m.group(1)),
                    city=_clean_text(m.group(2)),
                    region=m.group(3).upper(),
                    postal_code=m.group(4),
                    country="US",
                )
        if not profile.telephone:
            pm = PHONE_RE.search(full_text)
            if pm:
                profile.telephone = pm.group(0)
        if not profile.search_action_url:
            for form in soup.find_all("form"):
                act = (form.get("action") or "").strip()
                inp = form.find("input", attrs={"name": True})
                qname = inp.get("name", "").strip() if inp else ""
                if ("search" in act.lower() or qname in ("q", "s", "query", "search")) and qname:
                    search_base = urljoin(base_url, act or "/")
                    sep = "&" if "?" in search_base else "?"
                    profile.search_action_url = f"{search_base}{sep}{qname}={{search_term_string}}"
                    break

    combined_text = " ".join(
        [p.meta_description + " " + " ".join(p.paragraphs) + " " + " ".join(p.list_items) + " " + p.visible_text for p in pages]
    )
    if not profile.number_of_rooms:
        rm = ROOMS_COUNT_RE.search(combined_text)
        if rm:
            profile.number_of_rooms = int(rm.group(1))
    if profile.star_rating is None:
        sm = STAR_RATING_RE.search(combined_text)
        if sm:
            raw_star = sm.group(1) or sm.group(2)
            if raw_star:
                profile.star_rating = float(len(raw_star)) if "*" in raw_star else float(raw_star)
    if not profile.registration_cin:
        cm = CIN_RE.search(combined_text)
        if cm:
            profile.registration_cin = cm.group(1).strip()
    rate_m = ROOM_RATES_RE.search(combined_text)
    if rate_m:
        profile.price_range = _clean_text(rate_m.group(1))
    if not profile.checkin_time:
        cim = CHECKIN_RE.search(combined_text)
        if cim:
            profile.checkin_time = _clean_text(cim.group(1))
    if not profile.checkout_time:
        com = CHECKOUT_RE.search(combined_text)
        if com:
            profile.checkout_time = _clean_text(com.group(1))
    if profile.smoking_allowed is None and ("smoke-free" in combined_text.lower() or "non-smoking" in combined_text.lower()):
        profile.smoking_allowed = False
    for p in pages:
        for h in p.hours:
            if h not in profile.opening_hours:
                profile.opening_hours.append(h)
    if not profile.available_languages and raw_home_html:
        lang_m = re.search(r'<html[^>]+lang=["\']([a-zA-Z\-]{2,10})["\']', raw_home_html, re.I)
        if lang_m:
            profile.available_languages = [lang_m.group(1)]
    if "michelin key" in combined_text.lower() and "One MICHELIN Key" not in profile.awards:
        profile.awards.append("One MICHELIN Key")
    if "cashless" in combined_text.lower() and not profile.payment_accepted:
        profile.payment_accepted = "Credit Card, Debit Card, Apple Pay"
    if "pet friendly" in combined_text.lower() or "pet-friendly" in combined_text.lower():
        if not profile.pets_allowed:
            profile.pets_allowed = "Pet friendly (specific policies apply; contact concierge for details)."

    if not explicit_entity:
        home_signals = f"{base_url} {home.title if home else ''} {profile.site_name}".lower()
        product_pages = sum(1 for p in pages if p.page_type == "product" or "/products/" in p.canonical_url.lower())
        room_pages = sum(1 for p in pages if p.page_type in ("rooms", "hotel"))
        has_hotel_signals = (
            room_pages > 0
            or profile.number_of_rooms is not None
            or bool(profile.checkin_time)
            or any(k in home_signals for k in ("hotel", "resort", "inn ", "lodging", "boutique hotel"))
        )
        has_store_signals = (
            product_pages >= 1
            or any(k in home_signals for k in ("store", "shop", "outdoors", "boutique", "collections"))
            or "add to cart" in combined_text.lower()
        )
        has_restaurant_signals = any(k in home_signals for k in ("restaurant", "bistro", "cafe", "pizzeria", "steakhouse"))
        has_agency_signals = any(
            k in home_signals
            for k in ("marketing", "agency", "seo", "ota management", "case studies", "google ads", "facebook ads", "website audit", "digital marketing", "consulting")
        )
        has_property_signals = any(bool(p.rooms) for p in pages) or any(
            k in combined_text.lower() for k in ("check-in", "check-out", "book a room", "guest rooms")
        )

        if has_agency_signals and not has_property_signals:
            profile.entity_type = "ProfessionalService"
        elif has_store_signals and not has_hotel_signals:
            profile.entity_type = "Store"
        elif has_hotel_signals:
            profile.entity_type = "Hotel"
        elif has_restaurant_signals:
            profile.entity_type = "Restaurant"
        else:
            profile.entity_type = "LocalBusiness"

    amen_page = next((p for p in pages if p.page_type == "amenities"), None)
    if amen_page:
        amen_candidates: List[Dict[str, Any]] = []
        seen_am: Set[str] = set()
        for faq in amen_page.faqs:
            for item in re.findall(r"([A-Z][A-Za-z0-9&\-\s/]{3,42}):\s*([^.;]{10,120})", faq.answer):
                name = _clean_text(item[0])
                if name.lower() not in seen_am:
                    seen_am.add(name.lower())
                    amen_candidates.append({
                        "@type": "LocationFeatureSpecification",
                        "name": name,
                        "value": True,
                        "description": _clean_text(item[1]),
                    })
        for kw, label in [
            ("24-hour room service", "24-Hour Room Service"),
            ("honor bar", "The Honor Bar"),
            ("valet parking", "Valet Parking"),
            ("digital check-in", "Digital Check-In"),
            ("evening turndown", "Evening Turndown Service"),
            ("complimentary wi-fi", "Complimentary Wi-Fi"),
            ("chromecast", "In-Room Chromecast"),
            ("fitness center", "Fitness Center Access"),
            ("rooftop pool", "Rooftop Pool Access"),
            ("pet friendly", "Pet-Friendly Accommodations"),
        ]:
            if kw in " ".join(amen_page.paragraphs).lower() and label.lower() not in seen_am:
                seen_am.add(label.lower())
                amen_candidates.append({"@type": "LocationFeatureSpecification", "name": label, "value": True})
        profile.amenities = amen_candidates[:18]

    return profile


async def crawl_site_detailed(
    target_urls: List[str],
    *,
    max_pages: int = 8,
    max_depth: int = 3,
    concurrency: int = 4,
    delay_s: float = 0.05,
    timeout_s: float = 15.0,
    respect_robots: bool = True,
    use_playwright_fallback: bool = False,
    config: Optional[CrawlConfig] = None,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> CrawlReport:
    """Crawl a website (sitemap-first + BFS internal links) honoring robots.txt and returning CrawlReport."""
    if config is not None:
        max_pages = config.max_pages
        max_depth = config.max_depth
        concurrency = config.concurrency
        delay_s = config.delay_s
        timeout_s = config.timeout_s
        respect_robots = config.respect_robots
        use_playwright_fallback = config.use_playwright_fallback
        ua = config.user_agent or USER_AGENT
    else:
        ua = USER_AGENT

    cleaned = [normalize_url(u) for u in target_urls if u.strip()]
    if not cleaned:
        raise ValueError("At least one valid URL is required.")

    first_url = cleaned[0]
    parsed = urlparse(first_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}/"

    errors: List[CrawlError] = []
    skipped_robots: List[str] = []
    discovered_urls: List[str] = []

    client_kwargs: Dict[str, Any] = {"headers": {"User-Agent": ua}}
    if transport is not None:
        client_kwargs["transport"] = transport

    async with httpx.AsyncClient(**client_kwargs) as client:
        robots = (
            await fetch_robots_policy(client, base_url, user_agent=ua, timeout_s=min(timeout_s, 10.0))
            if respect_robots
            else RobotsPolicy(user_agent=ua)
        )
        effective_delay = max(delay_s, min(robots.crawl_delay, 2.0)) if robots.crawl_delay else delay_s

        raw_home_html = ""
        try:
            home_resp = await client.get(base_url, follow_redirects=True, timeout=timeout_s)
            if home_resp.status_code == 200:
                raw_home_html = home_resp.text
        except Exception as exc:
            logger.info("Prefetch of homepage %s failed: %s", base_url, exc)

        is_single_root = len(cleaned) == 1 and cleaned[0].rstrip("/") == base_url.rstrip("/")

        queue: deque[Tuple[str, int]] = deque()
        seen_urls: Set[str] = set()

        def _enqueue(candidate: str, depth: int) -> None:
            norm = normalize_url(candidate)
            if not norm or not _same_site(norm, base_url) or is_asset_url(norm):
                return
            key = norm.rstrip("/")
            if key in seen_urls or depth > max_depth:
                return
            seen_urls.add(key)
            discovered_urls.append(norm)
            queue.append((norm, depth))

        if is_single_root:
            _enqueue(base_url, 0)
            sitemap_urls = await _fetch_sitemap_urls(
                client, base_url, extra_sitemaps=robots.sitemaps, timeout_s=timeout_s
            )
            for sm_u in sitemap_urls:
                _enqueue(sm_u, 1)
            if raw_home_html and max_depth >= 1:
                hsoup = BeautifulSoup(raw_home_html, "lxml")
                for link in _extract_internal_links(hsoup, base_url, base_url):
                    _enqueue(link, 1)
        else:
            for explicit_u in cleaned[:max_pages]:
                _enqueue(explicit_u, 0)

        pages: List[PageData] = []
        seen_canonicals: Set[str] = set()
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _crawl_one(target: str, depth: int) -> Tuple[Optional[PageData], List[str]]:
            if respect_robots and not robots.can_fetch(target):
                logger.info("Blocked by robots.txt: %s", target)
                skipped_robots.append(target)
                return None, []
            async with sem:
                if effective_delay > 0:
                    await asyncio.sleep(effective_delay)
                try:
                    resp = await client.get(target, follow_redirects=True, timeout=timeout_s)
                    if resp.status_code >= 400:
                        msg = f"HTTP {resp.status_code}"
                        logger.warning("HTTP error crawling %s: %s", target, msg)
                        errors.append(CrawlError(url=target, stage="fetch", error=msg))
                        return None, []
                    html = resp.text
                    final_url = str(resp.url)
                    status_code = resp.status_code
                    fetch_method = "httpx"
                except Exception as exc:
                    logger.warning("Fetch error crawling %s: %s", target, exc)
                    errors.append(CrawlError(url=target, stage="fetch", error=str(exc)))
                    return None, []

            try:
                soup = BeautifulSoup(html, "lxml")
                if use_playwright_fallback and _needs_playwright_fallback(html, soup):
                    pw = await _fetch_with_playwright(target, timeout_s=timeout_s, user_agent=ua)
                    if pw is not None:
                        html, final_url, status_code = pw
                        fetch_method = "playwright"
                        soup = BeautifulSoup(html, "lxml")

                canon_tag = soup.find("link", rel="canonical")
                canon = (
                    normalize_url(urljoin(final_url, canon_tag["href"]))
                    if canon_tag and canon_tag.get("href")
                    else normalize_url(final_url)
                )
                ptype, _ = classify_page(
                    canon,
                    base_url,
                    _clean_text(soup.title.string) if soup.title and soup.title.string else "",
                    "",
                )
                venues = (
                    await _fetch_wp_venues(client, base_url, soup, timeout_s=timeout_s)
                    if ptype in ("private_events", "weddings")
                    else []
                )
                pdata = extract_page_data(
                    html,
                    target,
                    base_url,
                    final_url=final_url,
                    depth=depth,
                    fetch_method=fetch_method,
                    status_code=status_code,
                    venues=venues,
                )
                next_links = _extract_internal_links(soup, final_url, base_url) if (is_single_root and depth < max_depth) else []
                return pdata, next_links
            except Exception as exc:
                logger.warning("Parse error crawling %s: %s", target, exc)
                errors.append(CrawlError(url=target, stage="parse", error=str(exc)))
                return None, []

        while queue and len(pages) < max_pages:
            remaining = max_pages - len(pages)
            batch_size = min(len(queue), max(1, concurrency), remaining)
            batch = [queue.popleft() for _ in range(batch_size)]
            results = await asyncio.gather(*[_crawl_one(u, d) for u, d in batch])
            for (orig_u, d), (pdata, next_links) in zip(batch, results):
                if pdata is not None:
                    canon_key = pdata.canonical_url.rstrip("/")
                    if canon_key not in seen_canonicals:
                        seen_canonicals.add(canon_key)
                        pages.append(pdata)
                    else:
                        logger.info("Deduplicated canonical URL %s (from %s)", pdata.canonical_url, orig_u)
                for nl in next_links:
                    _enqueue(nl, d + 1)

        profile_pages = list(pages)
        if not any(p.page_type == "home" for p in pages) and raw_home_html:
            home_extract = extract_page_data(raw_home_html, base_url, base_url, final_url=base_url, depth=0)
            profile_pages.insert(0, home_extract)

        profile = build_site_profile(base_url, profile_pages, raw_home_html=raw_home_html)
        return CrawlReport(
            profile=profile,
            pages=pages[:max_pages],
            errors=errors,
            skipped_robots=skipped_robots,
            discovered_urls=discovered_urls,
        )


async def crawl_site(
    target_urls: List[str],
    max_pages: int = 8,
    *,
    max_depth: int = 3,
    concurrency: int = 4,
    delay_s: float = 0.05,
    timeout_s: float = 15.0,
    respect_robots: bool = True,
    use_playwright_fallback: bool = False,
) -> Tuple[SiteProfile, List[PageData]]:
    """Crawl a full site (from root URL) or list of page URLs and return (SiteProfile, List[PageData])."""
    report = await crawl_site_detailed(
        target_urls,
        max_pages=max_pages,
        max_depth=max_depth,
        concurrency=concurrency,
        delay_s=delay_s,
        timeout_s=timeout_s,
        respect_robots=respect_robots,
        use_playwright_fallback=use_playwright_fallback,
    )
    return report.profile, report.pages
