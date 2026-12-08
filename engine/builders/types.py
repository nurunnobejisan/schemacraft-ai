"""Per-page Schema.org builders for all 13 canonical page types (never fabricating missing data)."""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Tuple

from ..models import MissingField, PageData, SiteProfile
from .site import site_entity_id


def _slug_id(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "item").lower()).strip("-")
    return s or "item"


def build_breadcrumb_node(profile: SiteProfile, page: PageData) -> Dict[str, Any]:
    """Build BreadcrumbList from extracted DOM breadcrumbs or canonical URL hierarchy."""
    url = page.canonical_url
    if page.breadcrumbs:
        elements = []
        for idx, b in enumerate(page.breadcrumbs, start=1):
            item: Dict[str, Any] = {"@type": "ListItem", "position": idx, "name": b.name}
            if b.url:
                item["item"] = b.url
            elif idx == len(page.breadcrumbs):
                item["item"] = url
            elements.append(item)
        return {"@type": "BreadcrumbList", "@id": f"{url}#breadcrumb", "itemListElement": elements}

    label = page.tab_title.replace(" Page Schema", "").replace(" Schema", "").strip() or "Page"
    if page.page_type == "home" or url.rstrip("/") == profile.base_url.rstrip("/"):
        items = [{"@type": "ListItem", "position": 1, "name": "Home", "item": profile.base_url}]
    else:
        items = [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": profile.base_url},
            {"@type": "ListItem", "position": 2, "name": label, "item": url},
        ]
    return {"@type": "BreadcrumbList", "@id": f"{url}#breadcrumb", "itemListElement": items}


def build_webpage_node(
    profile: SiteProfile,
    page: PageData,
    webpage_type: str = "WebPage",
    main_entity_id: str = "",
) -> Tuple[Dict[str, Any], List[MissingField]]:
    """Build WebPage / AboutPage / ContactPage / CollectionPage node linked to site entities."""
    base = profile.base_url
    url = page.canonical_url
    missing: List[MissingField] = []

    desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
    if not desc:
        missing.append(MissingField(
            field="description",
            schema_type=webpage_type,
            severity="recommended",
            reason="Page has no meta description or leading paragraph.",
        ))

    node: Dict[str, Any] = {
        "@type": webpage_type,
        "@id": f"{url}#webpage",
        "url": url,
        "name": page.title or page.h1 or page.tab_title or url,
        "isPartOf": {"@id": f"{base}#website"},
        "about": {"@id": site_entity_id(profile)},
        "breadcrumb": {"@id": f"{url}#breadcrumb"},
        "inLanguage": page.in_language or "en-US",
        "speakable": {
            "@type": "SpeakableSpecification",
            "cssSelector": ["h1", "meta[name='description']"],
        },
    }
    if desc:
        node["description"] = desc
    if page.date_published:
        node["datePublished"] = page.date_published
    if page.date_modified:
        node["dateModified"] = page.date_modified
    if page.keywords:
        node["keywords"] = page.keywords
    if main_entity_id:
        node["mainEntity"] = {"@id": main_entity_id}

    hero = page.og_image or (page.images[0].url if page.images else "")
    if hero:
        pimg: Dict[str, Any] = {
            "@type": "ImageObject",
            "@id": f"{url}#primaryimage",
            "url": hero,
            "contentUrl": hero,
        }
        if page.og_image_caption:
            pimg["caption"] = page.og_image_caption
        elif page.images and page.images[0].caption:
            pimg["caption"] = page.images[0].caption
        if page.og_image_width and page.og_image_height:
            pimg["width"] = page.og_image_width
            pimg["height"] = page.og_image_height
        node["primaryImageOfPage"] = pimg
    return node, missing


def _build_home(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    return [], [], "WebPage", site_entity_id(profile)


def _build_about(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    return [], [], "AboutPage", f"{profile.base_url}#organization"


def _build_contact(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    missing: List[MissingField] = []
    if not (page.nap.phone or profile.telephone):
        missing.append(MissingField(
            field="telephone",
            schema_type="ContactPage",
            severity="required",
            reason="Contact page has no telephone number in DOM or tel: links.",
        ))
    if not (page.nap.email or profile.email):
        missing.append(MissingField(
            field="email",
            schema_type="ContactPage",
            severity="recommended",
            reason="Contact page has no email address in mailto: links.",
        ))
    return [], missing, "ContactPage", site_entity_id(profile)


def _build_faq(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    missing: List[MissingField] = []
    if not page.faqs:
        missing.append(MissingField(
            field="mainEntity",
            schema_type="FAQPage",
            severity="required",
            reason="No question/answer pairs detected on FAQ page.",
        ))
        return [], missing, "WebPage", site_entity_id(profile)

    faq_id = f"{url}#faq"
    node = {
        "@type": "FAQPage",
        "@id": faq_id,
        "url": url,
        "mainEntity": [
            {
                "@type": "Question",
                "name": f.question,
                "acceptedAnswer": {"@type": "Answer", "text": f.answer},
            }
            for f in page.faqs
        ],
    }
    return [node], missing, "CollectionPage", faq_id


def _build_product(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    prod_id = f"{url}#product"
    missing: List[MissingField] = []

    prod: Dict[str, Any] = {
        "@type": "Product",
        "@id": prod_id,
        "name": page.h1 or page.title or page.tab_title,
        "url": url,
        "mainEntityOfPage": {"@id": f"{url}#webpage"},
        "brand": {"@type": "Brand", "name": page.brand_name} if page.brand_name else {"@id": f"{profile.base_url}#organization"},
    }
    if page.sku:
        prod["sku"] = page.sku
    if page.gtin:
        prod["gtin"] = page.gtin
    if page.mpn:
        prod["mpn"] = page.mpn
    if page.category:
        prod["category"] = page.category
    desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
    if desc:
        prod["description"] = desc
    else:
        missing.append(MissingField(field="description", schema_type="Product", severity="recommended", reason="Product description missing from page."))

    if page.images:
        prod["image"] = [
            {
                "@type": "ImageObject",
                "url": img.url,
                "contentUrl": img.url,
                **({"caption": img.caption} if img.caption else {}),
            }
            for img in page.images[:5]
        ]
    elif page.og_image:
        prod["image"] = [{"@type": "ImageObject", "url": page.og_image, "contentUrl": page.og_image}]
    else:
        missing.append(MissingField(field="image", schema_type="Product", severity="required", reason="Product image URL not found on page."))

    if page.prices:
        p0 = page.prices[0]
        offer: Dict[str, Any] = {
            "@type": "Offer",
            "url": url,
            "priceCurrency": p0.currency or "USD",
            "price": p0.amount,
            "seller": {"@id": f"{profile.base_url}#organization"},
        }
        if page.availability:
            offer["availability"] = page.availability
        prod["offers"] = offer
    else:
        missing.append(MissingField(
            field="offers.price",
            schema_type="Product",
            severity="required",
            reason="No price detected on Product page; never fabricated.",
        ))

    if page.ratings and page.ratings[0].rating_value is not None:
        r0 = page.ratings[0]
        agg: Dict[str, Any] = {
            "@type": "AggregateRating",
            "ratingValue": r0.rating_value,
            "bestRating": r0.best_rating or 5.0,
        }
        if r0.review_count is not None:
            agg["reviewCount"] = r0.review_count
        prod["aggregateRating"] = agg

    return [prod], missing, "ItemPage", prod_id


def _build_article(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    art_id = f"{url}#article"
    missing: List[MissingField] = []

    art: Dict[str, Any] = {
        "@type": "Article",
        "@id": art_id,
        "headline": (page.h1 or page.title or page.tab_title)[:110],
        "mainEntityOfPage": {"@id": f"{url}#webpage"},
        "publisher": {"@id": f"{profile.base_url}#organization"},
        "inLanguage": page.in_language or "en-US",
    }
    desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
    if desc:
        art["description"] = desc
    if page.visible_text:
        art["wordCount"] = len(page.visible_text.split())
    if page.category:
        art["articleSection"] = page.category
    if page.keywords:
        art["keywords"] = page.keywords
    hero = page.og_image or (page.images[0].url if page.images else "")
    if hero:
        art["image"] = [hero]
    else:
        missing.append(MissingField(field="image", schema_type="Article", severity="recommended", reason="Article lead image not found."))

    if page.author_name:
        art["author"] = [{"@type": "Person", "name": page.author_name}]
    else:
        missing.append(MissingField(
            field="author",
            schema_type="Article",
            severity="recommended",
            reason="No explicit author byline detected on Article page.",
        ))

    if page.date_published:
        art["datePublished"] = page.date_published
    else:
        missing.append(MissingField(
            field="datePublished",
            schema_type="Article",
            severity="recommended",
            reason="Verify explicit publication date before publishing rich Article markup.",
        ))

    if page.date_modified:
        art["dateModified"] = page.date_modified
    return [art], missing, "WebPage", art_id


def _build_service(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    svc_id = f"{url}#service"
    missing: List[MissingField] = []

    svc: Dict[str, Any] = {
        "@type": "Service",
        "@id": svc_id,
        "name": page.h1 or page.title or page.tab_title,
        "url": url,
        "provider": {"@id": f"{profile.base_url}#organization"},
    }
    desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
    if desc:
        svc["description"] = desc
    else:
        missing.append(MissingField(field="description", schema_type="Service", severity="recommended", reason="Service description not found on page."))

    if page.prices:
        p0 = page.prices[0]
        svc["offers"] = {
            "@type": "Offer",
            "price": p0.amount,
            "priceCurrency": p0.currency or "USD",
            "url": url,
        }

    nodes: List[Dict[str, Any]] = [svc]
    webpage_type = "CollectionPage" if page.page_type == "amenities" else "WebPage"
    if page.faqs:
        nodes.append({
            "@type": "FAQPage",
            "@id": f"{url}#faq",
            "url": url,
            "mainEntity": [
                {"@type": "Question", "name": f.question, "acceptedAnswer": {"@type": "Answer", "text": f.answer}}
                for f in page.faqs
            ],
        })
    return nodes, missing, webpage_type, svc_id


def _build_location(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    nodes: List[Dict[str, Any]] = []
    missing: List[MissingField] = []

    place_id = f"{url}#location"
    place: Dict[str, Any] = {
        "@type": "Place",
        "@id": place_id,
        "name": page.h1 or page.title or profile.site_name,
        "url": url,
    }
    if page.nap.address:
        place["address"] = page.nap.address
    elif any([profile.address.street, profile.address.city]):
        place["address"] = {"@id": f"{profile.base_url}#address"}
    else:
        missing.append(MissingField(field="address", schema_type="Place", severity="required", reason="No address found for Location page."))

    if page.hours:
        place["openingHours"] = page.hours
    nodes.append(place)

    if page.attractions:
        guide_id = f"{url}#attraction-guide"
        nodes.append({
            "@type": "TouristAttraction",
            "@id": guide_id,
            "name": page.h1 or page.title or f"Explore Near {profile.site_name or 'Location'}",
            "url": url,
        })
        items = []
        for idx, attr in enumerate(page.attractions, start=1):
            item_obj: Dict[str, Any] = {"@type": "TouristAttraction", "name": attr.name}
            if attr.description:
                item_obj["description"] = attr.description
            if attr.url:
                item_obj["sameAs"] = attr.url
            items.append({"@type": "ListItem", "position": idx, "item": item_obj})
        nodes.append({
            "@type": "ItemList",
            "@id": f"{url}#attractions-list",
            "name": f"Attractions Near {profile.site_name or 'Location'}",
            "numberOfItems": len(items),
            "itemListElement": items,
        })
    return nodes, missing, "CollectionPage", place_id


def _build_hotel(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    return [], [], "WebPage", site_entity_id(profile)


def _build_room(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    missing: List[MissingField] = []
    if not page.rooms:
        room_id = f"{url}#room"
        node: Dict[str, Any] = {
            "@type": "HotelRoom",
            "@id": room_id,
            "name": page.h1 or page.title or "Guest Room",
            "url": url,
            "containedInPlace": {"@id": site_entity_id(profile)},
        }
        desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
        if desc:
            node["description"] = desc
        if page.prices:
            node["offers"] = {"@type": "Offer", "price": page.prices[0].amount, "priceCurrency": page.prices[0].currency or "USD"}
        return [node], missing, "WebPage", room_id

    list_id = f"{url}#rooms"
    elements = []
    for idx, rm in enumerate(page.rooms, start=1):
        rtype = "Suite" if rm.is_suite else "HotelRoom"
        rnode: Dict[str, Any] = {
            "@type": rtype,
            "@id": f"{url}#room-{_slug_id(rm.name)}",
            "name": rm.name,
            "description": rm.description,
            "containedInPlace": {"@id": site_entity_id(profile)},
        }
        if rm.bed:
            rnode["bed"] = {"@type": "BedDetails", "typeOfBed": rm.bed}
        if rm.floor_size_sqft:
            rnode["floorSize"] = {"@type": "QuantitativeValue", "value": rm.floor_size_sqft, "unitCode": "FTK"}
        if rm.occupancy:
            rnode["occupancy"] = {"@type": "QuantitativeValue", "maxValue": rm.occupancy}
        elements.append({"@type": "ListItem", "position": idx, "item": rnode})

    return [{
        "@type": "ItemList",
        "@id": list_id,
        "name": f"Rooms & Suites - {profile.site_name or 'Hotel'}",
        "numberOfItems": len(elements),
        "itemListElement": elements,
    }], missing, "CollectionPage", list_id


def _build_event(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    missing: List[MissingField] = []
    if page.venues:
        list_id = f"{url}#venues"
        elements = []
        venue_nodes: List[Dict[str, Any]] = []
        for idx, v in enumerate(page.venues, start=1):
            vid = f"{url}#venue-{_slug_id(v.name)}"
            vnode: Dict[str, Any] = {
                "@type": "EventVenue",
                "@id": vid,
                "name": v.name,
                "containedInPlace": {"@id": site_entity_id(profile)},
            }
            if v.description:
                vnode["description"] = v.description
            if v.image:
                vnode["image"] = v.image
            if v.capacity:
                vnode["maximumAttendeeCapacity"] = v.capacity
            if v.floor_size_sqft:
                vnode["floorSize"] = {"@type": "QuantitativeValue", "value": v.floor_size_sqft, "unitCode": "FTK"}
            venue_nodes.append(vnode)
            elements.append({"@type": "ListItem", "position": idx, "item": {"@id": vid}})
        return [
            {
                "@type": "ItemList",
                "@id": list_id,
                "name": page.h1 or "Event Venues",
                "numberOfItems": len(elements),
                "itemListElement": elements,
            },
            *venue_nodes,
        ], missing, "CollectionPage", list_id

    ev_id = f"{url}#event"
    missing.append(MissingField(
        field="startDate",
        schema_type="Event",
        severity="required",
        reason="No ISO-8601 startDate extracted from page; provide event date/time manually.",
    ))
    ev: Dict[str, Any] = {
        "@type": "Event",
        "@id": ev_id,
        "name": page.h1 or page.title or "Event",
        "url": url,
        "organizer": {"@id": f"{profile.base_url}#organization"},
        "location": {"@id": site_entity_id(profile)},
    }
    desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
    if desc:
        ev["description"] = desc
    return [ev], missing, "WebPage", ev_id


def _build_category(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    nodes: List[Dict[str, Any]] = []
    main_id = f"{url}#collection"
    if page.images and page.page_type == "gallery":
        nodes.append({
            "@type": "ImageGallery",
            "@id": main_id,
            "name": page.h1 or page.title or "Image Gallery",
            "url": url,
            "image": [
                {"@type": "ImageObject", "url": img.url, "name": img.name, "caption": img.caption}
                for img in page.images[:20]
            ],
        })
    else:
        if page.collection_links:
            items = [
                {"@type": "ListItem", "position": i, "name": item["name"], "url": item["url"]}
                for i, item in enumerate(page.collection_links[:12], start=1)
            ]
        else:
            items = [
                {"@type": "ListItem", "position": i, "name": txt}
                for i, txt in enumerate(page.list_items[:15] or page.headings.get("h2", [])[:15], start=1)
            ]
        nodes.append({
            "@type": "ItemList",
            "@id": main_id,
            "name": page.h1 or page.title or "Category",
            "url": url,
            "numberOfItems": len(items),
            "itemListElement": items,
        })
    return nodes, [], "CollectionPage", main_id


def _build_person(profile: SiteProfile, page: PageData) -> Tuple[List[Dict[str, Any]], List[MissingField], str, str]:
    url = page.canonical_url
    person_id = f"{url}#person"
    missing: List[MissingField] = []
    person: Dict[str, Any] = {
        "@type": "Person",
        "@id": person_id,
        "name": page.h1 or (page.title.split(" - ")[0].strip() if page.title else "Team Member"),
        "url": url,
        "worksFor": {"@id": f"{profile.base_url}#organization"},
    }
    desc = page.meta_description or (page.paragraphs[0] if page.paragraphs else "")
    if desc:
        person["description"] = desc
    if page.images:
        person["image"] = page.images[0].url
    if page.social_links:
        person["sameAs"] = page.social_links
    return [person], missing, "ProfilePage", person_id


BuilderFn = Callable[[SiteProfile, PageData], Tuple[List[Dict[str, Any]], List[MissingField], str, str]]

BUILDER_REGISTRY: Dict[str, BuilderFn] = {
    "Home": _build_home,
    "About": _build_about,
    "Service": _build_service,
    "Product": _build_product,
    "Article": _build_article,
    "FAQ": _build_faq,
    "Contact": _build_contact,
    "Location": _build_location,
    "Hotel": _build_hotel,
    "Room": _build_room,
    "Event": _build_event,
    "Category": _build_category,
    "Person": _build_person,
}
