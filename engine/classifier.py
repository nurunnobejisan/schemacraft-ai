"""Deterministic + optional LLM fallback page-type classifier (13 canonical Schema.org types)."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .models import ClassificationResult, PageData

CANONICAL_PAGE_TYPES: Tuple[str, ...] = (
    "Home",
    "About",
    "Service",
    "Product",
    "Article",
    "FAQ",
    "Contact",
    "Location",
    "Hotel",
    "Room",
    "Event",
    "Category",
    "Person",
)

# Hospitality/legacy route rules preserved for existing generator & tests
PAGE_TYPE_RULES: List[Tuple[str, str, List[str]]] = [
    ("home", "Home Page Schema", []),
    ("gallery", "Gallery Page Schema", ["gallery", "photos", "photo-gallery"]),
    ("amenities", "Amenities & Experiences Page Schema", ["amenities", "amenity", "facilities", "wellness", "spa"]),
    ("weddings", "Weddings Page Schema", ["wedding", "weddings", "brides"]),
    ("private_events", "Private Events Page Schema", ["private-event", "private-events", "meetings", "meeting", "events", "gather", "banquet", "rfp"]),
    ("rooms", "Rooms & Suites Page Schema", ["rooms-suites", "bedrooms-suites", "rooms", "suites", "accommodations", "stay", "guestrooms"]),
    ("dining", "Dining & Bar Page Schema", ["dining", "eat-drink", "restaurant", "bar", "food-drink", "menu", "lounge", "rooftop"]),
    ("offers", "Offers & Packages Page Schema", ["offers", "special-offers", "packages", "deals", "promotions", "group-offers"]),
    ("explore", "Explore & Local Area Page Schema", ["explore", "local-area", "neighborhood", "things-to-do", "discover", "community", "guide", "attractions", "near-"]),
    ("faq", "FAQ Page Schema", ["faq", "faqs", "questions"]),
    ("about", "About & Story Page Schema", ["about", "our-story", "story", "history", "art-collection", "dog-friendly", "pet-friendly", "accessibility", "property-map"]),
    ("contact", "Contact Page Schema", ["contact", "contact-us", "get-in-touch", "reach-us"]),
    ("location", "Location Page Schema", ["location", "locations", "directions", "find-us", "visit-us", "branch"]),
    ("service", "Service Page Schema", ["service", "services", "solutions", "consulting", "capabilities"]),
    ("product", "Product Page Schema", ["product", "products", "shop", "item", "merch", "gear"]),
    ("article", "Article Page Schema", ["blog", "article", "articles", "news", "journal", "post", "insights"]),
    ("category", "Category Page Schema", ["category", "categories", "collection", "collections", "catalog"]),
    ("person", "Person & Team Page Schema", ["team", "staff", "leadership", "author", "people", "bio", "founder"]),
    ("hotel", "Hotel Overview Page Schema", ["hotel", "resort", "inn", "property"]),
]

# Crisp per-subpage tab titles so related pages get distinct Google Doc / report tabs
SPECIFIC_SLUG_TAB_RULES: List[Tuple[str, str, Tuple[str, ...]]] = [
    ("offers", "Group Offers Page Schema", ("group-offers", "group-bookings")),
    ("offers", "Special Offers Page Schema", ("special-offers",)),
    ("dining", "The Study Page Schema", ("the-study",)),
    ("explore", "Experiences Page Schema", ("experiences", "experience")),
    ("private_events", "Gather Page Schema", ("gather",)),
    ("private_events", "Meetings & Events Page Schema", ("meetings-events", "meetings")),
    ("explore", "Local Area Page Schema", ("local-area", "neighborhood")),
    ("about", "Our Hotel Page Schema", ("our-hotel",)),
    ("about", "History Page Schema", ("history", "our-story")),
    ("about", "Dog-Friendly Page Schema", ("dog-friendly", "pet-friendly", "pets")),
    ("about", "Art Collection Page Schema", ("art-collection",)),
]

CANONICAL_TYPE_MAP: Dict[str, str] = {
    "home": "Home",
    "about": "About",
    "service": "Service",
    "amenities": "Service",
    "dining": "Service",
    "offers": "Service",
    "product": "Product",
    "article": "Article",
    "faq": "FAQ",
    "contact": "Contact",
    "location": "Location",
    "explore": "Location",
    "hotel": "Hotel",
    "rooms": "Room",
    "room": "Room",
    "private_events": "Event",
    "weddings": "Event",
    "event": "Event",
    "category": "Category",
    "gallery": "Category",
    "person": "Person",
    "generic": "Service",
}

CANONICAL_URL_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "About": ("about", "our-story", "story", "history", "mission", "values"),
    "Service": ("service", "services", "solutions", "consulting", "amenities", "dining", "spa", "packages", "offers", "marketing", "seo", "ota-management", "audit", "agency"),
    "Product": ("product", "products", "shop/", "store/", "/p/", "sku", "buy"),
    "Article": ("blog", "article", "articles", "news", "journal", "insights", "/posts/", "case-stud", "portfolio"),
    "FAQ": ("faq", "faqs", "frequently-asked", "questions", "help-center"),
    "Contact": ("contact", "contact-us", "get-in-touch", "support"),
    "Location": ("location", "locations", "directions", "visit-us", "explore", "neighborhood", "near-"),
    "Hotel": ("hotel", "resort", "boutique-hotel", "lodging"),
    "Room": ("room", "rooms", "suite", "suites", "accommodations", "guestrooms"),
    "Event": ("event", "events", "wedding", "weddings", "private-events", "meetings", "conference", "calendar"),
    "Category": ("category", "categories", "collection", "collections", "catalog", "gallery"),
    "Person": ("team", "staff", "author", "leadership", "founder", "bio", "people"),
}

JSONLD_TYPE_TO_CANONICAL: Dict[str, str] = {
    "WebSite": "Home",
    "AboutPage": "About",
    "Service": "Service",
    "Product": "Product",
    "Article": "Article",
    "BlogPosting": "Article",
    "NewsArticle": "Article",
    "FAQPage": "FAQ",
    "ContactPage": "Contact",
    "Place": "Location",
    "TouristAttraction": "Location",
    "Hotel": "Hotel",
    "LodgingBusiness": "Hotel",
    "HotelRoom": "Room",
    "Suite": "Room",
    "Event": "Event",
    "EventVenue": "Event",
    "CollectionPage": "Category",
    "ItemList": "Category",
    "Person": "Person",
}


def canonical_to_tab_title(canonical_type: str, fallback_slug: str = "Page") -> str:
    """Return a clean human tab title for one of the 13 canonical page types."""
    labels = {
        "Home": "Home Page Schema",
        "About": "About Page Schema",
        "Service": "Service Page Schema",
        "Product": "Product Page Schema",
        "Article": "Article Page Schema",
        "FAQ": "FAQ Page Schema",
        "Contact": "Contact Page Schema",
        "Location": "Location Page Schema",
        "Hotel": "Hotel Page Schema",
        "Room": "Room Page Schema",
        "Event": "Event Page Schema",
        "Category": "Category Page Schema",
        "Person": "Person Page Schema",
    }
    return labels.get(canonical_type, f"{fallback_slug} Schema")


def classify_page(url: str, base_url: str, title: str = "", h1: str = "") -> Tuple[str, str]:
    """Return (page_type, human_tab_title) for a URL and page metadata."""
    parsed = urlparse(url)
    base_parsed = urlparse(base_url)
    path = parsed.path.strip("/").lower()
    base_path = base_parsed.path.strip("/").lower()

    if path == base_path or path == "":
        return "home", "Home Page Schema"

    leaf = path.split("/")[-1]
    for ptype, specific_tab, slug_tokens in SPECIFIC_SLUG_TAB_RULES:
        if leaf in slug_tokens:
            return ptype, specific_tab

    combined = f"{path} {title.lower()} {h1.lower()}"
    for ptype, default_tab, keywords in PAGE_TYPE_RULES:
        if ptype == "home":
            continue
        if any(kw in path for kw in keywords):
            return ptype, default_tab

    for ptype, default_tab, keywords in PAGE_TYPE_RULES:
        if ptype == "home":
            continue
        if any(kw in combined for kw in keywords):
            return ptype, default_tab

    slug = path.split("/")[-1].replace("-", " ").replace("_", " ").title()
    return "generic", f"{slug or 'Page'} Schema"


def _flatten_jsonld_types(blocks: List[Dict[str, Any]]) -> List[str]:
    types: List[str] = []
    for block in blocks:
        nodes = block.get("@graph") if isinstance(block.get("@graph"), list) else [block]
        for n in nodes:
            if not isinstance(n, dict):
                continue
            t = n.get("@type")
            if isinstance(t, list):
                types.extend(str(x) for x in t)
            elif t:
                types.append(str(t))
    return types


def classify_page_detailed(
    page: PageData,
    base_url: str = "",
    *,
    llm_classifier: Optional[Callable[[PageData], Optional[Tuple[str, str]]]] = None,
    confidence_threshold: float = 0.6,
) -> ClassificationResult:
    """Classify a PageData into one of the 13 canonical Schema.org types with confidence and reasons."""
    resolved_base = base_url or page.canonical_url
    legacy_type, legacy_tab = classify_page(page.canonical_url, resolved_base, page.title, page.h1)

    parsed = urlparse(page.canonical_url)
    base_parsed = urlparse(resolved_base)
    path = parsed.path.strip("/").lower()
    base_path = base_parsed.path.strip("/").lower()

    if path == base_path or path == "":
        return ClassificationResult(
            page_type="home",
            canonical_type="Home",
            tab_title="Home Page Schema",
            confidence=0.99,
            reasons=["URL path matches site root/homepage"],
            method="deterministic",
        )

    scores: Dict[str, float] = {t: 0.0 for t in CANONICAL_PAGE_TYPES}
    reasons_by_type: Dict[str, List[str]] = {t: [] for t in CANONICAL_PAGE_TYPES}

    def _add(ctype: str, pts: float, reason: str) -> None:
        if ctype in scores:
            scores[ctype] += pts
            reasons_by_type[ctype].append(reason)

    # 1. URL path signals
    for ctype, kws in CANONICAL_URL_KEYWORDS.items():
        hits = [kw for kw in kws if kw in path]
        if hits:
            _add(ctype, 0.52, f"URL path matched keyword(s): {', '.join(hits[:3])}")

    # 2. Existing JSON-LD @type signals
    existing_types = _flatten_jsonld_types(page.existing_jsonld)
    for et in existing_types:
        mapped = JSONLD_TYPE_TO_CANONICAL.get(et)
        if mapped and mapped != "Home":
            _add(mapped, 0.55, f"Existing JSON-LD contains @{et}")

    # 3. Title / H1-H3 / DOM signals
    head_text = " ".join([page.title, page.h1, *page.headings.get("h2", [])]).lower()
    for ctype, kws in CANONICAL_URL_KEYWORDS.items():
        hits = [kw for kw in kws if kw in head_text]
        if hits:
            _add(ctype, 0.25, f"Heading/title matched: {', '.join(hits[:2])}")

    if len(page.faqs) >= 2:
        _add("FAQ", 0.45, f"Detected {len(page.faqs)} FAQ question/answer pairs in DOM")
    if page.rooms:
        _add("Room", 0.48, f"Extracted {len(page.rooms)} room/suite entities")
    if page.venues:
        _add("Event", 0.48, f"Extracted {len(page.venues)} event venue entities")
    if page.prices and ("add to cart" in page.visible_text.lower() or "in stock" in page.visible_text.lower() or "sku" in page.visible_text.lower()):
        _add("Product", 0.45, "Detected product pricing + cart/SKU signals")
    elif page.prices and "product" in path:
        _add("Product", 0.25, "Detected price values on product URL")
    if (page.nap.phone or page.nap.address or page.nap.email) and ("contact" in head_text or "get in touch" in page.visible_text.lower()):
        _add("Contact", 0.35, "Detected NAP contact info with contact heading")
    if page.hours and page.nap.address:
        _add("Location", 0.25, "Detected physical address and opening hours")
    if "published" in page.visible_text.lower() or "by " in head_text or "min read" in page.visible_text.lower():
        _add("Article", 0.25, "Detected article/author/reading-time metadata")

    # Prevent B2B agencies serving hotels from being misclassified as physical Hotels
    agency_signals = ("marketing", "agency", "seo", "ota", "digital marketing", "case study", "website audit", "consulting")
    combined_sig = f"{path} {head_text}"
    has_agency_sig = any(sig in combined_sig for sig in agency_signals)
    has_property_sig = bool(page.rooms) or any(k in page.visible_text.lower() for k in ("check-in", "check-out", "book a room", "guest rooms"))
    if has_agency_sig and not has_property_sig:
        scores["Hotel"] = 0.0
        scores["Room"] = 0.0

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_type, best_score = ranked[0]
    confidence = round(min(0.99, best_score), 2)

    if best_score < confidence_threshold and llm_classifier is not None:
        try:
            llm_out = llm_classifier(page)
            if llm_out and llm_out[0] in CANONICAL_PAGE_TYPES:
                llm_type, llm_reason = llm_out
                return ClassificationResult(
                    page_type=legacy_type if legacy_type != "generic" else llm_type.lower(),
                    canonical_type=llm_type,
                    tab_title=legacy_tab if legacy_type != "generic" else canonical_to_tab_title(llm_type),
                    confidence=0.78,
                    reasons=[llm_reason or "Classified via LLM fallback"],
                    method="llm",
                )
        except Exception:
            pass

    if best_score <= 0.0:
        mapped_legacy = CANONICAL_TYPE_MAP.get(legacy_type, "Service")
        return ClassificationResult(
            page_type=legacy_type,
            canonical_type=mapped_legacy,
            tab_title=legacy_tab,
            confidence=0.35,
            reasons=["Low-signal generic page; defaulted to Service/WebPage"],
            method="deterministic",
        )

    final_ptype = legacy_type if legacy_type != "generic" else best_type.lower()
    final_tab = legacy_tab if legacy_type != "generic" else canonical_to_tab_title(best_type)
    return ClassificationResult(
        page_type=final_ptype,
        canonical_type=best_type,
        tab_title=final_tab,
        confidence=max(0.2, confidence),
        reasons=reasons_by_type[best_type][:5],
        method="deterministic",
    )
