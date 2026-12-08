"""Site-wide Schema.org entity builders (Organization, WebSite, LocalBusiness / Hotel)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ..models import MissingField, SiteProfile


def build_address_node(profile: SiteProfile) -> Dict[str, Any]:
    """Build a PostalAddress node solely from observed SiteProfile address fields."""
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


def site_entity_id(profile: SiteProfile) -> str:
    """Return the canonical @id fragment for the root business/organization entity."""
    return f"{profile.base_url}#hotel" if (profile.entity_type or "") == "Hotel" else f"{profile.base_url}#business"


def build_site_entities(profile: SiteProfile) -> Tuple[List[Dict[str, Any]], List[MissingField]]:
    """Build Organization, WebSite, and LocalBusiness/Store/Hotel nodes once with stable @ids."""
    base = profile.base_url
    org_id = f"{base}#organization"
    biz_id = site_entity_id(profile)
    site_id = f"{base}#website"
    missing: List[MissingField] = []

    org_node: Dict[str, Any] = {
        "@type": "Organization",
        "@id": org_id,
        "name": profile.site_name or base,
        "url": base,
    }
    if profile.description:
        org_node["description"] = profile.description
    if profile.logo:
        org_node["logo"] = {
            "@type": "ImageObject",
            "@id": f"{base}#logo",
            "url": profile.logo,
            "contentUrl": profile.logo,
        }
    else:
        missing.append(MissingField(
            field="logo",
            schema_type="Organization",
            severity="recommended",
            reason="Add an Organization logo URL for brand Knowledge Panel eligibility.",
        ))
    if profile.same_as:
        org_node["sameAs"] = list(profile.same_as)
    if profile.telephone:
        org_node["telephone"] = profile.telephone
    if profile.email:
        org_node["email"] = profile.email
    if profile.telephone or profile.email:
        cp: Dict[str, Any] = {
            "@type": "ContactPoint",
            "contactType": "customer service",
        }
        if profile.telephone:
            cp["telephone"] = profile.telephone
        if profile.email:
            cp["email"] = profile.email
        if profile.available_languages:
            cp["availableLanguage"] = profile.available_languages
        org_node["contactPoint"] = cp

    biz_type = profile.entity_type or "LocalBusiness"
    biz_node: Dict[str, Any] = {
        "@type": biz_type,
        "@id": biz_id,
        "name": profile.site_name or base,
        "url": base,
        "parentOrganization": {"@id": org_id},
    }
    if profile.description:
        biz_node["description"] = profile.description
    if profile.logo:
        biz_node["logo"] = {"@id": f"{base}#logo"}
    if profile.hero_images:
        biz_node["image"] = profile.hero_images[:4]
    if profile.telephone:
        biz_node["telephone"] = profile.telephone
    else:
        missing.append(MissingField(
            field="telephone",
            schema_type=biz_type,
            severity="recommended",
            reason="No phone number found on site; provide telephone manually if available.",
        ))
    if profile.email:
        biz_node["email"] = profile.email
    if profile.same_as:
        biz_node["sameAs"] = list(profile.same_as)
    if profile.has_map:
        biz_node["hasMap"] = profile.has_map
    if profile.geo:
        biz_node["geo"] = {"@type": "GeoCoordinates", **profile.geo}
    if profile.opening_hours:
        biz_node["openingHours"] = profile.opening_hours
    if profile.payment_accepted:
        biz_node["paymentAccepted"] = profile.payment_accepted
    if profile.currencies_accepted:
        biz_node["currenciesAccepted"] = profile.currencies_accepted
    if profile.price_range and biz_type in ("Hotel", "Restaurant", "LocalBusiness", "Store"):
        biz_node["priceRange"] = profile.price_range

    if any([profile.address.street, profile.address.city, profile.address.region]):
        biz_node["address"] = build_address_node(profile)
    else:
        missing.append(MissingField(
            field="address",
            schema_type=biz_type,
            severity="recommended",
            reason="No physical street/city address detected on crawled pages.",
        ))

    if biz_type == "Hotel":
        if profile.checkin_time:
            biz_node["checkinTime"] = profile.checkin_time
        if profile.checkout_time:
            biz_node["checkoutTime"] = profile.checkout_time
        if profile.number_of_rooms:
            biz_node["numberOfRooms"] = profile.number_of_rooms
        if profile.pets_allowed:
            biz_node["petsAllowed"] = profile.pets_allowed
        if profile.star_rating is not None:
            biz_node["starRating"] = {"@type": "Rating", "ratingValue": profile.star_rating, "bestRating": 5}
        if profile.available_languages:
            biz_node["availableLanguage"] = profile.available_languages
        if profile.smoking_allowed is not None:
            biz_node["smokingAllowed"] = profile.smoking_allowed
        if profile.registration_cin:
            biz_node["identifier"] = {"@type": "PropertyValue", "propertyID": "CIN", "value": profile.registration_cin}
        if profile.slogan:
            biz_node["slogan"] = profile.slogan
        if profile.legal_name:
            biz_node["legalName"] = profile.legal_name
        if profile.awards:
            biz_node["award"] = profile.awards if len(profile.awards) > 1 else profile.awards[0]
        if profile.amenities:
            biz_node["amenityFeature"] = profile.amenities

    website_node: Dict[str, Any] = {
        "@type": "WebSite",
        "@id": site_id,
        "url": base,
        "name": profile.site_name or base,
        "inLanguage": profile.available_languages[0] if profile.available_languages else "en-US",
        "publisher": {"@id": org_id},
        "about": {"@id": biz_id},
    }
    if profile.description:
        website_node["description"] = profile.description
    if profile.search_action_url:
        website_node["potentialAction"] = {
            "@type": "SearchAction",
            "target": {
                "@type": "EntryPoint",
                "urlTemplate": profile.search_action_url,
            },
            "query-input": "required name=search_term_string",
        }

    return [website_node, org_node, biz_node], missing
