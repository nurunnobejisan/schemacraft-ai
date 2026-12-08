"""Async website crawler and structured content extractor for SchemaCraft Studio."""

import asyncio
import json
import re
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .classifier import classify_page
from .models import (
    AddressInfo,
    AttractionItem,
    FAQItem,
    ImageItem,
    OfferItem,
    PageExtract,
    RoomItem,
    SiteProfile,
    VenueItem,
)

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
}

US_ADDRESS_RE = re.compile(
    r"(\d{1,6}\s+[A-Za-z0-9.\s'-]{3,50}?(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Pike|Court|Ct|Place|Pl|Square|Sq|Parkway|Pkwy)\.?)"
    r"[,\s]+([A-Za-z.\s'-]{2,35})[,\s]+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)",
    re.I,
)
PHONE_RE = re.compile(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SQFT_RE = re.compile(r"(\d[\d,]*)\s*(?:sq\.?\s*ft\.?|square\s+feet)", re.I)
CAP_RE = re.compile(r"(?:up\s+to|capacity\s*(?:of|:)?|seats?)\s*(\d{1,4})\s*(?:guests?|people)?", re.I)
ROOMS_COUNT_RE = re.compile(r"(\d{2,4})\s+(?:luxurious\s+|boutique\s+|guest\s*)?(?:rooms|guestrooms|rooms\s+and\s+suites)", re.I)


def normalize_url(raw: str) -> str:
    raw = raw.strip()
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    parsed = urlparse(raw)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc
    path = parsed.path or "/"
    if not path.endswith("/") and "." not in path.split("/")[-1]:
        path += "/"
    return f"{scheme}://{netloc}{path}"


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
        except Exception:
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


async def _fetch_sitemap_urls(client: httpx.AsyncClient, base_url: str) -> List[str]:
    found: List[str] = []
    for sm in ("sitemap_index.xml", "page-sitemap.xml", "sitemap.xml"):
        try:
            r = await client.get(urljoin(base_url, sm), timeout=10.0)
            if r.status_code == 200 and "<loc>" in r.text:
                locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", r.text)
                for loc in locs:
                    if loc.endswith(".xml") and ("page" in loc or "post" not in loc):
                        try:
                            sub = await client.get(loc, timeout=10.0)
                            if sub.status_code == 200:
                                found.extend(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sub.text))
                        except Exception:
                            pass
                    elif not loc.endswith(".xml"):
                        found.append(loc)
                if found:
                    break
        except Exception:
            continue
    return found


def _filter_candidate_urls(urls: List[str], base_url: str, max_pages: int) -> List[str]:
    base_host = urlparse(base_url).netloc.lower().lstrip("www.")
    seen: Set[str] = set()
    ordered: List[str] = [base_url]
    seen.add(base_url.rstrip("/"))

    for u in urls:
        p = urlparse(u)
        host = p.netloc.lower().lstrip("www.")
        if host != base_host:
            continue
        path = p.path.strip("/").lower()
        if any(skip in path for skip in SKIP_SLUGS):
            continue
        if any(path.endswith(ext) for ext in (".pdf", ".jpg", ".png", ".webp", ".xml", ".css", ".js")):
            continue
        norm = normalize_url(u)
        key = norm.rstrip("/")
        if key not in seen:
            seen.add(key)
            ordered.append(norm)
        if len(ordered) >= max_pages:
            break
    return ordered[:max_pages]


async def _fetch_wp_venues(client: httpx.AsyncClient, base_url: str, soup: BeautifulSoup) -> List[VenueItem]:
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
                timeout=8.0,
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

    # 2. Harvest DOM question-answer pairs (Elementor accordions, headings ending with '?', dt/dd)
    for dt in soup.find_all("dt"):
        qtext = _clean_text(dt.get_text(" ", strip=True))
        dd = dt.find_next_sibling("dd")
        atext = _clean_text(dd.get_text(" ", strip=True)) if dd else ""
        if qtext and atext and len(atext) > 15 and qtext.lower() not in seen_q:
            seen_q.add(qtext.lower())
            faqs.append(FAQItem(question=qtext, answer=atext))

    # Elementor / accordion items or headings ending in ?
    for acc_title in soup.select(".elementor-tab-title, .accordion-title, h2, h3, h4, summary"):
        qtext = _clean_text(acc_title.get_text(" ", strip=True))
        if not qtext.endswith("?") or len(qtext) < 10 or len(qtext) > 180:
            continue
        if qtext.lower() in seen_q:
            continue
        # Look for sibling content container or next p/ul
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
    # Also scan known landmark mentions in body text if list is empty or sparse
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

    # Scan cards/sections with h2/h3 + nearby p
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


async def fetch_and_extract_page(client: httpx.AsyncClient, url: str, base_url: str) -> Optional[PageExtract]:
    """Fetch a single URL and extract all structured signals needed for schema generation."""
    try:
        resp = await client.get(url, follow_redirects=True, timeout=15.0)
        if resp.status_code >= 400:
            return None
        final_url = str(resp.url)
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception:
        return None

    canon_tag = soup.find("link", rel="canonical")
    canonical_url = normalize_url(canon_tag["href"]) if canon_tag and canon_tag.get("href") else normalize_url(final_url)
    redirected_from = url if normalize_url(url).rstrip("/") != canonical_url.rstrip("/") else None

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

    h1_el = soup.find("h1")
    h1 = _clean_text(h1_el.get_text(" ", strip=True)) if h1_el else ""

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

    # Extract images (preserving order and deduplicating)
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

    # Extract visible paragraphs & list items
    soup_clean = BeautifulSoup(resp.text, "lxml")
    for bad in soup_clean(["script", "style", "noscript", "svg", "nav", "footer"]):
        bad.decompose()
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

    faqs = _extract_faqs(soup, jsonld_nodes)
    attractions = _extract_attractions(jsonld_nodes, soup_clean) if page_type == "explore" else []
    venues = await _fetch_wp_venues(client, base_url, soup) if page_type in ("private_events", "weddings") else []
    rooms, offers = _extract_rooms_or_offers(soup_clean, page_type, canonical_url)

    return PageExtract(
        requested_url=url,
        canonical_url=canonical_url,
        redirected_from=redirected_from,
        page_type=page_type,
        tab_title=tab_title,
        title=title,
        meta_description=meta_desc,
        h1=h1,
        og_image=og_image,
        og_image_width=og_w,
        og_image_height=og_h,
        og_image_caption=og_cap,
        paragraphs=paragraphs[:25],
        list_items=list_items[:40],
        faqs=faqs,
        images=images[:40],
        venues=venues,
        rooms=rooms,
        offers=offers,
        attractions=attractions,
        existing_jsonld=raw_jsonld,
    )


def build_site_profile(base_url: str, pages: List[PageExtract], raw_home_html: str = "") -> SiteProfile:
    """Synthesize a unified SiteProfile from all crawled pages."""
    profile = SiteProfile(base_url=base_url)
    home = next((p for p in pages if p.page_type == "home"), pages[0] if pages else None)

    all_nodes: List[Dict[str, Any]] = []
    for p in pages:
        all_nodes.extend(_flatten_graph(p.existing_jsonld))

    # Harvest existing Hotel / Restaurant / Organization JSON-LD
    for n in all_nodes:
        ntype = n.get("@type")
        types = ntype if isinstance(ntype, list) else [ntype]
        if any(t in ("Hotel", "Restaurant", "LodgingBusiness", "LocalBusiness", "Organization") for t in types):
            if not profile.site_name and n.get("name"):
                profile.site_name = _clean_text(str(n["name"]))
            if "Restaurant" in types and profile.entity_type == "Hotel":
                profile.entity_type = "Restaurant"
            elif "Hotel" in types:
                profile.entity_type = "Hotel"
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

    if home:
        if not profile.site_name:
            # Extract clean brand name from title like "Luxury Hotels in New Orleans - Maison Métier"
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

    # Parse raw HTML links / text across home for phone, email, address, social, booking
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
            elif any(s in low for s in ("instagram.com/", "facebook.com/", "linkedin.com/", "twitter.com/", "x.com/")):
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

    # Scan all crawled pages for room count, Michelin / awards, cashless payment, amenities
    combined_text = " ".join(
        [p.meta_description + " " + " ".join(p.paragraphs) + " " + " ".join(p.list_items) for p in pages]
    )
    if not profile.number_of_rooms:
        rm = ROOMS_COUNT_RE.search(combined_text)
        if rm:
            profile.number_of_rooms = int(rm.group(1))
    if "michelin key" in combined_text.lower() and "One MICHELIN Key" not in profile.awards:
        profile.awards.append("One MICHELIN Key")
    if "cashless" in combined_text.lower() and not profile.payment_accepted:
        profile.payment_accepted = "Credit Card, Debit Card, Apple Pay"
    if "pet friendly" in combined_text.lower() or "pet-friendly" in combined_text.lower():
        if not profile.pets_allowed:
            profile.pets_allowed = "Pet friendly (specific policies apply; contact concierge for details)."

    # Harvest amenities from amenities page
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


async def crawl_site(
    target_urls: List[str],
    max_pages: int = 8,
) -> Tuple[SiteProfile, List[PageExtract]]:
    """Crawl a full site (from root URL) or a user-specified list of page URLs."""
    cleaned = [normalize_url(u) for u in target_urls if u.strip()]
    first_url = cleaned[0]
    parsed = urlparse(first_url)
    base_url = f"{parsed.scheme}://{parsed.netloc}/"

    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
        raw_home_html = ""
        try:
            home_resp = await client.get(base_url, follow_redirects=True, timeout=15.0)
            if home_resp.status_code == 200:
                raw_home_html = home_resp.text
        except Exception:
            pass

        if len(cleaned) == 1 and cleaned[0].rstrip("/") == base_url.rstrip("/"):
            # Discover pages from sitemap + homepage nav links
            sitemap_urls = await _fetch_sitemap_urls(client, base_url)
            nav_urls: List[str] = []
            if raw_home_html:
                hsoup = BeautifulSoup(raw_home_html, "lxml")
                for a in hsoup.find_all("a", href=True):
                    href = urljoin(base_url, a["href"].strip())
                    if href.startswith(base_url) and "#" not in href:
                        nav_urls.append(href)
            urls_to_crawl = _filter_candidate_urls(nav_urls + sitemap_urls, base_url, max_pages=max_pages)
        else:
            # Crawl the exact URLs provided (plus homepage in background for SiteProfile if not included)
            urls_to_crawl = cleaned[:max_pages]

        tasks = [fetch_and_extract_page(client, u, base_url) for u in urls_to_crawl]
        results = await asyncio.gather(*tasks)
        pages = [r for r in results if r is not None]

        # If homepage wasn't in the user's explicit list, parse it briefly for SiteProfile enrichment
        profile_pages = list(pages)
        if not any(p.page_type == "home" for p in pages) and raw_home_html:
            home_extract = await fetch_and_extract_page(client, base_url, base_url)
            if home_extract:
                profile_pages.insert(0, home_extract)

        profile = build_site_profile(base_url, profile_pages, raw_home_html=raw_home_html)
        return profile, pages
