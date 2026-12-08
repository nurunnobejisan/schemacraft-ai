"""Generate interconnected Schema.org @graph JSON-LD payloads for each crawled page."""

import json
import re
from typing import Any, Dict, List, Set

from .models import PageExtract, PageSchemaResult, SiteProfile
from .validator import extract_graph_topology, validate_schema


def _slug_id(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "item").lower()).strip("-")
    return s or "item"


def _flatten_types(blocks: List[Dict[str, Any]]) -> List[str]:
    types: List[str] = []
    seen: Set[str] = set()
    for b in blocks:
        nodes = b.get("@graph", [b]) if isinstance(b.get("@graph"), list) else [b]
        for n in nodes:
            if not isinstance(n, dict):
                continue
            t = n.get("@type")
            tlist = t if isinstance(t, list) else ([t] if t else [])
            for item in tlist:
                if item not in seen:
                    seen.add(item)
                    types.append(str(item))
    return types


def _website_node(profile: SiteProfile) -> Dict[str, Any]:
    base = profile.base_url
    return {
        "@type": "WebSite",
        "@id": f"{base}#website",
        "url": base,
        "name": profile.site_name or base,
        "inLanguage": "en-US",
        "publisher": {"@id": f"{base}#hotel"},
    }


def _address_node(profile: SiteProfile) -> Dict[str, Any]:
    base = profile.base_url
    addr: Dict[str, Any] = {
        "@type": "PostalAddress",
        "@id": f"{base}#address",
        "addressCountry": profile.address.country or "US",
    }
    if profile.address.street:
        addr["streetAddress"] = profile.address.street
    if profile.address.city:
        addr["addressLocality"] = profile.address.city
    if profile.address.region:
        addr["addressRegion"] = profile.address.region
    if profile.address.postal_code:
        addr["postalCode"] = profile.address.postal_code
    return addr


def _primary_entity_node(profile: SiteProfile, page: PageExtract) -> Dict[str, Any]:
    base = profile.base_url
    node: Dict[str, Any] = {
        "@type": profile.entity_type or "Hotel",
        "@id": f"{base}#hotel",
        "name": profile.site_name or page.title or base,
        "url": base,
    }
    if profile.description:
        node["description"] = profile.description
    if profile.logo:
        node["logo"] = profile.logo
    if profile.hero_images:
        node["image"] = profile.hero_images[:4]
    elif page.og_image:
        node["image"] = [page.og_image]
    if profile.telephone:
        node["telephone"] = profile.telephone
    if profile.email:
        node["email"] = profile.email
    if profile.price_range:
        node["priceRange"] = profile.price_range
    if profile.payment_accepted:
        node["currenciesAccepted"] = "USD"
        node["paymentAccepted"] = profile.payment_accepted
    if profile.checkin_time:
        node["checkinTime"] = profile.checkin_time
    if profile.checkout_time:
        node["checkoutTime"] = profile.checkout_time
    if profile.number_of_rooms:
        node["numberOfRooms"] = profile.number_of_rooms
    if profile.awards:
        node["award"] = profile.awards if len(profile.awards) > 1 else profile.awards[0]
    if profile.pets_allowed:
        node["petsAllowed"] = profile.pets_allowed

    if any([profile.address.street, profile.address.city, profile.address.region]):
        node["address"] = _address_node(profile)
    if profile.geo:
        node["geo"] = {
            "@type": "GeoCoordinates",
            "latitude": profile.geo["latitude"],
            "longitude": profile.geo["longitude"],
        }
    if profile.has_map:
        node["hasMap"] = profile.has_map
    if profile.same_as:
        node["sameAs"] = profile.same_as
    if profile.booking_url:
        node["potentialAction"] = {
            "@type": "ReserveAction",
            "target": {
                "@type": "EntryPoint",
                "urlTemplate": profile.booking_url,
                "inLanguage": "en-US",
                "actionPlatform": [
                    "https://schema.org/DesktopWebPlatform",
                    "https://schema.org/MobileWebPlatform",
                ],
            },
            "result": {
                "@type": "LodgingReservation" if profile.entity_type != "Restaurant" else "FoodEstablishmentReservation",
                "name": f"Book at {profile.site_name or 'our property'}",
            },
        }

    if page.page_type == "amenities" and profile.amenities:
        node["amenityFeature"] = profile.amenities
    elif page.page_type in ("private_events", "weddings"):
        contacts = []
        if profile.sales_email:
            contacts.append({
                "@type": "ContactPoint",
                "telephone": profile.telephone,
                "email": profile.sales_email,
                "contactType": "private events and sales",
                "areaServed": "US",
                "availableLanguage": ["English"],
            })
        if profile.email:
            contacts.append({
                "@type": "ContactPoint",
                "telephone": profile.telephone,
                "email": profile.email,
                "contactType": "guest services",
                "areaServed": "US",
                "availableLanguage": ["English"],
            })
        if contacts:
            node["contactPoint"] = contacts
        quote_action = {
            "@type": "QuoteAction",
            "name": "Request an event proposal",
            "target": page.canonical_url,
        }
        if "potentialAction" in node:
            node["potentialAction"] = [node["potentialAction"], quote_action]
        else:
            node["potentialAction"] = quote_action

    return node


def _breadcrumb_node(profile: SiteProfile, page: PageExtract) -> Dict[str, Any]:
    base = profile.base_url
    url = page.canonical_url
    label = page.tab_title.replace(" Page Schema", "").replace(" Schema", "").strip()
    if page.page_type == "home":
        items = [{"@type": "ListItem", "position": 1, "name": "Home", "item": base}]
    else:
        items = [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": base},
            {"@type": "ListItem", "position": 2, "name": label, "item": url},
        ]
    return {
        "@type": "BreadcrumbList",
        "@id": f"{url}#breadcrumb",
        "itemListElement": items,
    }


def _webpage_node(
    profile: SiteProfile,
    page: PageExtract,
    webpage_type: str = "WebPage",
    main_entity_id: str = "",
) -> Dict[str, Any]:
    base = profile.base_url
    url = page.canonical_url
    wp: Dict[str, Any] = {
        "@type": webpage_type,
        "@id": f"{url}#webpage",
        "url": url,
        "name": page.title or page.h1 or page.tab_title,
        "description": page.meta_description or (page.paragraphs[0] if page.paragraphs else profile.description),
        "inLanguage": "en-US",
        "isPartOf": {"@id": f"{base}#website"},
        "about": {"@id": f"{base}#hotel"},
        "mainEntity": {"@id": main_entity_id or f"{base}#hotel"},
        "breadcrumb": {"@id": f"{url}#breadcrumb"},
    }
    hero = page.og_image or (page.images[0].url if page.images else "")
    if hero:
        img_obj: Dict[str, Any] = {
            "@type": "ImageObject",
            "@id": f"{url}#primaryimage",
            "url": hero,
            "contentUrl": hero,
        }
        if page.og_image_width:
            img_obj["width"] = page.og_image_width
        if page.og_image_height:
            img_obj["height"] = page.og_image_height
        if page.og_image_caption or page.h1:
            img_obj["caption"] = page.og_image_caption or page.h1
        wp["primaryImageOfPage"] = img_obj
    return wp


def generate_page_schema(profile: SiteProfile, page: PageExtract) -> PageSchemaResult:
    """Build a validated Schema.org @graph JSON-LD document for a single page."""
    base = profile.base_url
    url = page.canonical_url
    hotel_id = f"{base}#hotel"
    address_id = f"{base}#address"

    graph: List[Dict[str, Any]] = [
        _website_node(profile),
        _primary_entity_node(profile, page),
    ]

    webpage_type = "WebPage"
    main_entity_id = hotel_id

    if page.page_type == "amenities":
        webpage_type = "CollectionPage"
        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))
        if page.faqs:
            graph.append({
                "@type": "FAQPage",
                "@id": f"{url}#faq",
                "url": url,
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f.question,
                        "acceptedAnswer": {"@type": "Answer", "text": f.answer},
                    }
                    for f in page.faqs
                ],
            })

    elif page.page_type == "explore":
        webpage_type = "CollectionPage"
        guide_node: Dict[str, Any] = {
            "@type": "TouristAttraction",
            "@id": f"{url}#attraction-guide",
            "name": page.h1 or page.title or f"Explore Near {profile.site_name}",
            "url": url,
            "description": page.meta_description or (page.paragraphs[0] if page.paragraphs else ""),
            "touristType": ["Leisure Travelers", "Couples", "Families", "Cultural Travelers"],
            "isAccessibleForFree": True,
        }
        if any([profile.address.street, profile.address.city]):
            guide_node["address"] = {"@id": address_id}
        if profile.geo:
            guide_node["geo"] = {"@type": "GeoCoordinates", **profile.geo}
        graph.append(guide_node)

        if page.attractions:
            list_id = f"{url}#attractions-list"
            main_entity_id = list_id
            items = []
            for idx, attr in enumerate(page.attractions, start=1):
                item_obj: Dict[str, Any] = {
                    "@type": "TouristAttraction",
                    "name": attr.name,
                }
                if attr.description:
                    item_obj["description"] = attr.description
                if attr.tourist_types:
                    item_obj["touristType"] = attr.tourist_types
                if attr.is_free is not None:
                    item_obj["isAccessibleForFree"] = attr.is_free
                if attr.address:
                    item_obj["address"] = attr.address
                if attr.geo:
                    item_obj["geo"] = attr.geo
                if attr.url:
                    item_obj["sameAs"] = attr.url
                items.append({"@type": "ListItem", "position": idx, "item": item_obj})
            graph.append({
                "@type": "ItemList",
                "@id": list_id,
                "name": f"Attractions Near {profile.site_name}",
                "numberOfItems": len(items),
                "itemListElement": items,
            })

        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))

    elif page.page_type in ("private_events", "weddings"):
        if page.venues:
            venues_list_id = f"{url}#venues"
            main_entity_id = venues_list_id
            list_elements = []
            venue_nodes = []
            for idx, v in enumerate(page.venues, start=1):
                vid = f"{url}#{_slug_id(v.name)}"
                list_elements.append({"@type": "ListItem", "position": idx, "item": {"@id": vid}})
                vtype: Any = ["EventVenue", "BarOrPub", "Restaurant"] if "bar" in v.description.lower() else "EventVenue"
                vnode: Dict[str, Any] = {
                    "@type": vtype,
                    "@id": vid,
                    "name": v.name,
                    "url": url,
                    "description": v.description or f"Private event venue at {profile.site_name}.",
                    "containedInPlace": {"@id": hotel_id},
                }
                if v.image:
                    vnode["image"] = v.image
                if v.same_as:
                    vnode["sameAs"] = v.same_as
                if profile.telephone:
                    vnode["telephone"] = profile.telephone
                if any([profile.address.street, profile.address.city]):
                    vnode["address"] = {"@id": address_id}
                if v.capacity:
                    vnode["maximumAttendeeCapacity"] = v.capacity
                if v.floor_size_sqft:
                    vnode["floorSize"] = {
                        "@type": "QuantitativeValue",
                        "value": v.floor_size_sqft,
                        "unitCode": "FTK",
                        "unitText": "square feet",
                    }
                venue_nodes.append(vnode)

            graph.append({
                "@type": "ItemList",
                "@id": venues_list_id,
                "name": f"Event & Wedding Venues at {profile.site_name}",
                "numberOfItems": len(list_elements),
                "itemListElement": list_elements,
            })
            graph.extend(venue_nodes)
        else:
            venue_id = f"{url}#venue"
            main_entity_id = venue_id
            vnode = {
                "@type": "EventVenue",
                "@id": venue_id,
                "name": f"{profile.site_name} Event & Wedding Venues",
                "url": url,
                "description": page.meta_description or (page.paragraphs[0] if page.paragraphs else ""),
                "containedInPlace": {"@id": hotel_id},
            }
            if any([profile.address.street, profile.address.city]):
                vnode["address"] = {"@id": address_id}
            graph.append(vnode)

        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))

    elif page.page_type == "gallery":
        webpage_type = "CollectionPage"
        gal_id = f"{url}#gallery"
        main_entity_id = gal_id
        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append({
            "@type": "ImageGallery",
            "@id": gal_id,
            "url": url,
            "name": f"{profile.site_name} Photo Gallery",
            "description": page.meta_description or (page.paragraphs[0] if page.paragraphs else ""),
            "about": {"@id": hotel_id},
            "isPartOf": {"@id": f"{base}#website"},
            "associatedMedia": [
                {
                    "@type": "ImageObject",
                    "name": img.name or f"{profile.site_name} Photo {i}",
                    "caption": img.caption or img.name or profile.site_name,
                    "contentUrl": img.url,
                    "url": img.url,
                }
                for i, img in enumerate(page.images, start=1)
            ],
        })
        graph.append(_breadcrumb_node(profile, page))

    elif page.page_type == "rooms":
        webpage_type = "CollectionPage"
        if page.rooms:
            rooms_list_id = f"{url}#rooms-list"
            main_entity_id = rooms_list_id
            room_items = []
            for idx, r in enumerate(page.rooms, start=1):
                robj: Dict[str, Any] = {
                    "@type": "Suite" if r.is_suite else "HotelRoom",
                    "name": r.name,
                    "description": r.description,
                }
                if r.bed:
                    robj["bed"] = r.bed
                if r.floor_size_sqft:
                    robj["floorSize"] = {"@type": "QuantitativeValue", "value": r.floor_size_sqft, "unitCode": "FTK", "unitText": "square feet"}
                if r.occupancy:
                    robj["occupancy"] = {"@type": "QuantitativeValue", "value": r.occupancy, "unitText": "guests"}
                room_items.append({"@type": "ListItem", "position": idx, "item": robj})
            graph.append({
                "@type": "ItemList",
                "@id": rooms_list_id,
                "name": f"Rooms & Suites at {profile.site_name}",
                "numberOfItems": len(room_items),
                "itemListElement": room_items,
            })
        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))

    elif page.page_type == "offers":
        webpage_type = "CollectionPage"
        if page.offers:
            offers_list_id = f"{url}#offers-list"
            main_entity_id = offers_list_id
            graph.append({
                "@type": "ItemList",
                "@id": offers_list_id,
                "name": f"Special Offers at {profile.site_name}",
                "numberOfItems": len(page.offers),
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": idx,
                        "item": {
                            "@type": "Offer",
                            "name": o.name,
                            "description": o.description,
                            "url": o.url or url,
                            "availability": "https://schema.org/InStock",
                        },
                    }
                    for idx, o in enumerate(page.offers, start=1)
                ],
            })
        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))

    elif page.page_type == "dining":
        rest_id = f"{url}#restaurant"
        main_entity_id = rest_id
        rest_node: Dict[str, Any] = {
            "@type": "Restaurant",
            "@id": rest_id,
            "name": page.h1 or f"Dining at {profile.site_name}",
            "url": url,
            "description": page.meta_description or (page.paragraphs[0] if page.paragraphs else ""),
            "containedInPlace": {"@id": hotel_id},
        }
        if profile.telephone:
            rest_node["telephone"] = profile.telephone
        if any([profile.address.street, profile.address.city]):
            rest_node["address"] = {"@id": address_id}
        if profile.dining_reservation_url:
            rest_node["acceptsReservations"] = True
            rest_node["potentialAction"] = {
                "@type": "ReserveAction",
                "target": {"@type": "EntryPoint", "urlTemplate": profile.dining_reservation_url},
                "result": {"@type": "FoodEstablishmentReservation", "name": "Reserve a table"},
            }
        graph.append(rest_node)
        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))

    else:
        if page.page_type == "about":
            webpage_type = "AboutPage"
        graph.append(_webpage_node(profile, page, webpage_type, main_entity_id))
        graph.append(_breadcrumb_node(profile, page))
        if page.faqs:
            graph.append({
                "@type": "FAQPage",
                "@id": f"{url}#faq",
                "url": url,
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": f.question,
                        "acceptedAnswer": {"@type": "Answer", "text": f.answer},
                    }
                    for f in page.faqs
                ],
            })

    schema_obj = {
        "@context": "https://schema.org",
        "@graph": graph,
    }
    schema_json = json.dumps(schema_obj, indent=2, ensure_ascii=False)
    script_html = f'<script type="application/ld+json">\n{schema_json}\n</script>'

    score, checks = validate_schema(schema_obj)
    nodes, edges = extract_graph_topology(schema_obj)
    existing_types = _flatten_types(page.existing_jsonld)
    generated_types = _flatten_types([schema_obj])

    return PageSchemaResult(
        tab_title=page.tab_title,
        page_type=page.page_type,
        canonical_url=url,
        redirected_from=page.redirected_from,
        title=page.title or page.tab_title,
        meta_description=page.meta_description,
        schema_obj=schema_obj,
        script_html=script_html,
        score=score,
        checks=checks,
        existing_types=existing_types,
        generated_types=generated_types,
        existing_jsonld=page.existing_jsonld,
        graph_nodes=nodes,
        graph_edges=edges,
    )
