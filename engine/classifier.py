"""Classify website pages into hospitality/business schema types and tab titles."""

from urllib.parse import urlparse
from typing import Tuple


PAGE_TYPE_RULES = [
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
]


def classify_page(url: str, base_url: str, title: str = "", h1: str = "") -> Tuple[str, str]:
    """Return (page_type, human_tab_title) for a URL and page metadata."""
    parsed = urlparse(url)
    base_parsed = urlparse(base_url)
    path = parsed.path.strip("/").lower()
    base_path = base_parsed.path.strip("/").lower()

    if path == base_path or path == "":
        return "home", "Home Page Schema"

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
