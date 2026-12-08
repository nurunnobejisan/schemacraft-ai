"""Official Schema.org V30.1 (2026-09-16) Hotel vocabulary, property spec, and SFT training examples."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple, Union

SCHEMA_ORG_VERSION = "V30.1"
SCHEMA_ORG_RELEASE_DATE = "2026-09-16"

HOTEL_HIERARCHY: Tuple[Tuple[str, ...], ...] = (
    ("Thing", "Organization", "LocalBusiness", "LodgingBusiness", "Hotel"),
    ("Thing", "Place", "LocalBusiness", "LodgingBusiness", "Hotel"),
)

# Complete Schema.org V30.1 Hotel property table grouped by defining class
HOTEL_PROPERTY_SPEC: Dict[str, Dict[str, Any]] = {
    # --- LodgingBusiness ---
    "amenityFeature": {"defined_on": "LodgingBusiness", "expected_types": ["LocationFeatureSpecification"], "description": "An amenity feature (e.g. a characteristic or service) of the Accommodation."},
    "audience": {"defined_on": "LodgingBusiness", "expected_types": ["Audience"], "description": "An intended audience for whom the lodging is created."},
    "availableLanguage": {"defined_on": "LodgingBusiness", "expected_types": ["Language", "Text"], "description": "Language someone may use at the place (IETF BCP 47 standard)."},
    "checkinTime": {"defined_on": "LodgingBusiness", "expected_types": ["DateTime", "Time"], "description": "The earliest someone may check into a lodging establishment."},
    "checkoutTime": {"defined_on": "LodgingBusiness", "expected_types": ["DateTime", "Time"], "description": "The latest someone may check out of a lodging establishment."},
    "numberOfRooms": {"defined_on": "LodgingBusiness", "expected_types": ["Number", "QuantitativeValue"], "description": "The number of rooms (excluding bathrooms and closets)."},
    "petsAllowed": {"defined_on": "LodgingBusiness", "expected_types": ["Boolean", "Text"], "description": "Indicates whether pets are allowed to enter the lodging business."},
    "starRating": {"defined_on": "LodgingBusiness", "expected_types": ["Rating"], "description": "Official rating for a lodging business (e.g. HOTREC, DEHOGA, WHR, Hotelstars)."},
    # --- LocalBusiness ---
    "currenciesAccepted": {"defined_on": "LocalBusiness", "expected_types": ["Text"], "description": "Currency accepted in ISO 4217 format (e.g. USD, EUR)."},
    "floorLevel": {"defined_on": "LocalBusiness", "expected_types": ["Text"], "description": "Floor level for an Accommodation in a multi-storey building."},
    "openingHours": {"defined_on": "LocalBusiness", "expected_types": ["Text"], "description": "General opening hours (e.g. Mo-Su, Tu,Th 16:00-20:00)."},
    "paymentAccepted": {"defined_on": "LocalBusiness", "expected_types": ["Text"], "description": "Cash, Credit Card, Cryptocurrency, etc."},
    "priceRange": {"defined_on": "LocalBusiness", "expected_types": ["Text"], "description": "Price range of the business, e.g. $$$ or $100 - $240."},
    # --- Organization ---
    "acceptedPaymentMethod": {"defined_on": "Organization", "expected_types": ["LoanOrCredit", "PaymentMethod", "Text"], "description": "Payment methods accepted by the organization."},
    "actionableFeedbackPolicy": {"defined_on": "Organization", "expected_types": ["CreativeWork", "URL"], "description": "Statement about public engagement activities."},
    "address": {"defined_on": "Organization", "expected_types": ["PostalAddress", "Text"], "description": "Physical address of the item."},
    "agentInteractionStatistic": {"defined_on": "Organization", "expected_types": ["InteractionCounter"], "description": "Completed interactions for this entity."},
    "aggregateRating": {"defined_on": "Organization", "expected_types": ["AggregateRating"], "description": "Overall rating based on a collection of reviews or ratings."},
    "alumni": {"defined_on": "Organization", "expected_types": ["Person"], "description": "Alumni of an organization."},
    "areaServed": {"defined_on": "Organization", "expected_types": ["AdministrativeArea", "GeoShape", "Place", "Text"], "description": "Geographic area where a service or offered item is provided."},
    "authorizedRepresentative": {"defined_on": "Organization", "expected_types": ["Organization", "Person"], "description": "Authorized representative for a region or context."},
    "award": {"defined_on": "Organization", "expected_types": ["Text"], "description": "An award won by or for this item."},
    "brand": {"defined_on": "Organization", "expected_types": ["Brand", "Organization"], "description": "Brand(s) associated with or maintained by an organization."},
    "companyRegistration": {"defined_on": "Organization", "expected_types": ["Certification"], "description": "Official registration certification (e.g. Companies House / Chamber of Commerce)."},
    "contactPoint": {"defined_on": "Organization", "expected_types": ["ContactPoint"], "description": "A contact point for a person or organization."},
    "correctionsPolicy": {"defined_on": "Organization", "expected_types": ["CreativeWork", "URL"], "description": "Disclosure and correction policy for errors."},
    "department": {"defined_on": "Organization", "expected_types": ["Organization"], "description": "Department organization (e.g. restaurant or spa inside hotel)."},
    "dissolutionDate": {"defined_on": "Organization", "expected_types": ["Date"], "description": "Date the organization was dissolved."},
    "diversityPolicy": {"defined_on": "Organization", "expected_types": ["CreativeWork", "URL"], "description": "Statement on diversity policy."},
    "diversityStaffingReport": {"defined_on": "Organization", "expected_types": ["Article", "URL"], "description": "Report on staffing diversity issues."},
    "duns": {"defined_on": "Organization", "expected_types": ["Text"], "description": "Dun & Bradstreet DUNS number."},
    "email": {"defined_on": "Organization", "expected_types": ["Text"], "description": "Email address."},
    "employee": {"defined_on": "Organization", "expected_types": ["Person"], "description": "Someone working for this organization."},
    "ethicsPolicy": {"defined_on": "Organization", "expected_types": ["CreativeWork", "URL"], "description": "Statement about ethics policy."},
    "event": {"defined_on": "Organization", "expected_types": ["Event"], "description": "Upcoming or past event associated with this place or organization."},
    "faxNumber": {"defined_on": "Organization", "expected_types": ["Text"], "description": "The fax number."},
    "founder": {"defined_on": "Organization", "expected_types": ["Organization", "Person"], "description": "A person or organization who founded this organization."},
    "foundingDate": {"defined_on": "Organization", "expected_types": ["Date"], "description": "The date the organization was founded."},
    "foundingLocation": {"defined_on": "Organization", "expected_types": ["Place"], "description": "The place where the organization was founded."},
    "funder": {"defined_on": "Organization", "expected_types": ["Organization", "Person"], "description": "Sponsor or financial contributor."},
    "funding": {"defined_on": "Organization", "expected_types": ["Grant"], "description": "A Grant providing funding or sponsorship."},
    "globalLocationNumber": {"defined_on": "Organization", "expected_types": ["Text"], "description": "13-digit GS1 Global Location Number (GLN)."},
    "hasCertification": {"defined_on": "Organization", "expected_types": ["Certification"], "description": "Certification information about the organization or place."},
    "hasCredential": {"defined_on": "Organization", "expected_types": ["Credential"], "description": "Credential awarded to the Organization."},
    "hasGS1DigitalLink": {"defined_on": "Organization", "expected_types": ["URL"], "description": "GS1 digital link associated with the object."},
    "hasMemberProgram": {"defined_on": "Organization", "expected_types": ["MemberProgram"], "description": "Loyalty/membership program offered by an Organization."},
    "hasMerchantReturnPolicy": {"defined_on": "Organization", "expected_types": ["MerchantReturnPolicy"], "description": "Applicable MerchantReturnPolicy."},
    "hasOfferCatalog": {"defined_on": "Organization", "expected_types": ["OfferCatalog"], "description": "OfferCatalog listing for this Organization."},
    "hasPOS": {"defined_on": "Organization", "expected_types": ["Place"], "description": "Points-of-sale operated by the organization."},
    "hasShippingService": {"defined_on": "Organization", "expected_types": ["ShippingService"], "description": "Specification of a shipping service."},
    "interactionStatistic": {"defined_on": "Organization", "expected_types": ["InteractionCounter"], "description": "Interaction count statistic."},
    "isicV4": {"defined_on": "Organization", "expected_types": ["Text"], "description": "ISIC Revision 4 classification code."},
    "iso6523Code": {"defined_on": "Organization", "expected_types": ["Text"], "description": "ISO 6523 organization identifier (XXXX:YYYYYY:ZZZ)."},
    "keywords": {"defined_on": "Organization", "expected_types": ["DefinedTerm", "Text", "URL"], "description": "Keywords or tags describing the item."},
    "knowsAbout": {"defined_on": "Organization", "expected_types": ["Text", "Thing", "URL"], "description": "Topic known about."},
    "knowsLanguage": {"defined_on": "Organization", "expected_types": ["Language", "Text"], "description": "Known language (IETF BCP 47)."},
    "legalAddress": {"defined_on": "Organization", "expected_types": ["PostalAddress"], "description": "Officially registered legal address."},
    "legalName": {"defined_on": "Organization", "expected_types": ["Text"], "description": "Official registered company name."},
    "legalRepresentative": {"defined_on": "Organization", "expected_types": ["Person"], "description": "Legal representative such as CEO or administrator."},
    "leiCode": {"defined_on": "Organization", "expected_types": ["Text"], "description": "ISO 17442 Legal Entity Identifier."},
    "location": {"defined_on": "Organization", "expected_types": ["Place", "PostalAddress", "Text", "VirtualLocation"], "description": "Where an organization is located."},
    "logo": {"defined_on": "Organization", "expected_types": ["ImageObject", "URL"], "description": "An associated logo."},
    "makesOffer": {"defined_on": "Organization", "expected_types": ["Offer"], "description": "Products or services offered by the organization."},
    "member": {"defined_on": "Organization", "expected_types": ["Organization", "Person"], "description": "Member of an Organization."},
    "memberOf": {"defined_on": "Organization", "expected_types": ["MemberProgramTier", "Organization", "ProgramMembership"], "description": "Organization or ProgramMembership to which this Organization belongs."},
    "naics": {"defined_on": "Organization", "expected_types": ["Text"], "description": "NAICS industry classification code."},
    "nonprofitStatus": {"defined_on": "Organization", "expected_types": ["NonprofitType"], "description": "Non-profit legal status."},
    "numberOfEmployees": {"defined_on": "Organization", "expected_types": ["QuantitativeValue"], "description": "Number of employees."},
    "ownershipFundingInfo": {"defined_on": "Organization", "expected_types": ["AboutPage", "CreativeWork", "Text", "URL"], "description": "Ownership structure and funding info."},
    "owns": {"defined_on": "Organization", "expected_types": ["Thing"], "description": "Things owned by the organization."},
    "parentOrganization": {"defined_on": "Organization", "expected_types": ["Organization"], "description": "Larger parent organization."},
    "publishingPrinciples": {"defined_on": "Organization", "expected_types": ["CreativeWork", "URL"], "description": "Editorial/publishing principles."},
    "review": {"defined_on": "Organization", "expected_types": ["Review"], "description": "A review of the item."},
    "seeks": {"defined_on": "Organization", "expected_types": ["Demand"], "description": "Demand sought by the organization."},
    "skills": {"defined_on": "Organization", "expected_types": ["DefinedTerm", "Text"], "description": "Capabilities or competencies."},
    "slogan": {"defined_on": "Organization", "expected_types": ["Text"], "description": "Slogan or motto associated with the item."},
    "sponsor": {"defined_on": "Organization", "expected_types": ["Organization", "Person"], "description": "Sponsor supporting the item."},
    "subOrganization": {"defined_on": "Organization", "expected_types": ["Organization"], "description": "Subsidiary organization."},
    "taxID": {"defined_on": "Organization", "expected_types": ["Text"], "description": "Tax / Fiscal ID."},
    "unnamedSourcesPolicy": {"defined_on": "Organization", "expected_types": ["CreativeWork", "URL"], "description": "Policy on unnamed sources."},
    "vatID": {"defined_on": "Organization", "expected_types": ["Text"], "description": "Value-added Tax ID with national prefix."},
    # --- Place ---
    "additionalProperty": {"defined_on": "Place", "expected_types": ["PropertyValue"], "description": "Additional property-value pair."},
    "branchCode": {"defined_on": "Place", "expected_types": ["Text"], "description": "Short textual store/branch code."},
    "containedInPlace": {"defined_on": "Place", "expected_types": ["Place"], "description": "Containing place."},
    "containsPlace": {"defined_on": "Place", "expected_types": ["Place"], "description": "Contained sub-place (e.g. HotelRoom, Suite, EventVenue)."},
    "geo": {"defined_on": "Place", "expected_types": ["GeoCoordinates", "GeoShape"], "description": "Geo coordinates of the place."},
    "geoContains": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM contains geometry."},
    "geoCoveredBy": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM coveredBy geometry."},
    "geoCovers": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM covers geometry."},
    "geoCrosses": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM crosses geometry."},
    "geoDisjoint": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM disjoint geometry."},
    "geoEquals": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM equal geometry."},
    "geoIntersects": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM intersects geometry."},
    "geoOverlaps": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM overlaps geometry."},
    "geoTouches": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM touches geometry."},
    "geoWithin": {"defined_on": "Place", "expected_types": ["GeospatialGeometry", "Place"], "description": "DE-9IM within geometry."},
    "hasDriveThroughService": {"defined_on": "Place", "expected_types": ["Boolean"], "description": "Indicates drive-through availability."},
    "hasMap": {"defined_on": "Place", "expected_types": ["Map", "URL"], "description": "URL to a map of the place."},
    "isAccessibleForFree": {"defined_on": "Place", "expected_types": ["Boolean"], "description": "Whether the item or place is accessible for free."},
    "latitude": {"defined_on": "Place", "expected_types": ["Number", "Text"], "description": "WGS 84 latitude."},
    "longitude": {"defined_on": "Place", "expected_types": ["Number", "Text"], "description": "WGS 84 longitude."},
    "maximumAttendeeCapacity": {"defined_on": "Place", "expected_types": ["Integer"], "description": "Total number of individuals that may attend."},
    "openingHoursSpecification": {"defined_on": "Place", "expected_types": ["OpeningHoursSpecification"], "description": "Structured opening hours specification."},
    "photo": {"defined_on": "Place", "expected_types": ["ImageObject", "Photograph"], "description": "A photograph of this place."},
    "publicAccess": {"defined_on": "Place", "expected_types": ["Boolean"], "description": "Whether the place is open to public visitors."},
    "smokingAllowed": {"defined_on": "Place", "expected_types": ["Boolean"], "description": "Indicates whether smoking is allowed in the place."},
    "specialOpeningHoursSpecification": {"defined_on": "Place", "expected_types": ["OpeningHoursSpecification"], "description": "Special/holiday opening hours override."},
    "telephone": {"defined_on": "Place", "expected_types": ["Text"], "description": "The telephone number."},
    "tourBookingPage": {"defined_on": "Place", "expected_types": ["URL"], "description": "URL providing tour booking information."},
    # --- Thing ---
    "additionalType": {"defined_on": "Thing", "expected_types": ["Text", "URL"], "description": "Additional external vocabulary type."},
    "alternateName": {"defined_on": "Thing", "expected_types": ["Text"], "description": "An alias for the item."},
    "description": {"defined_on": "Thing", "expected_types": ["Text", "TextObject"], "description": "A description of the item."},
    "disambiguatingDescription": {"defined_on": "Thing", "expected_types": ["Text"], "description": "Short disambiguating description."},
    "identifier": {"defined_on": "Thing", "expected_types": ["PropertyValue", "Text", "URL"], "description": "Identifier such as ISBN, GTIN, UUID, or CIN registration code."},
    "image": {"defined_on": "Thing", "expected_types": ["ImageObject", "URL"], "description": "An image of the item."},
    "mainEntityOfPage": {"defined_on": "Thing", "expected_types": ["CreativeWork", "URL"], "description": "Page for which this thing is the main entity."},
    "name": {"defined_on": "Thing", "expected_types": ["Text"], "description": "The name of the item."},
    "owner": {"defined_on": "Thing", "expected_types": ["Organization", "Person"], "description": "Owner of this Thing."},
    "potentialAction": {"defined_on": "Thing", "expected_types": ["Action"], "description": "Potential Action for this thing."},
    "sameAs": {"defined_on": "Thing", "expected_types": ["URL"], "description": "Canonical identity reference URLs (Wikipedia, Wikidata, social profiles)."},
    "subjectOf": {"defined_on": "Thing", "expected_types": ["CreativeWork", "Event"], "description": "CreativeWork or Event about this Thing."},
    "url": {"defined_on": "Thing", "expected_types": ["URL"], "description": "URL of the item."},
}

HOTEL_ALLOWED_PROPERTIES: Set[str] = set(HOTEL_PROPERTY_SPEC.keys()) | {"@context", "@type", "@id"}

# Official Schema.org V30.1 Hotel Examples formatted as grounding & fine-tuning pairs
HOTEL_TRAINING_EXAMPLES: List[Dict[str, Any]] = [
    {
        "id": "schema-org-hotel-eg-0358",
        "source_url": "https://schema.org/Hotel#eg-0358",
        "title": "ACME Hotel Innsbruck (Star Rating + PriceRange + Address + Phone)",
        "input_html": (
            "<h1>ACME Hotel Innsbruck</h1>\n"
            "<span>A beautifully located business hotel right in the heart of the alps. "
            "Watch the sun rise over the scenic Inn valley while enjoying your morning coffee.</span>\n"
            "<span>Technikerstrasse 21</span> <span>6020</span> <span>Innsbruck</span> "
            "<span>Tyrol</span>, <span>Austria</span>\n"
            "Phone: +43 512 8000-0\n"
            "<img src=\"../media/hotel_front.png\" alt=\"Front view of the hotel\" />\n"
            "Star rating: ****\n"
            "Room rates: $100 - $240"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Hotel",
            "name": "ACME Hotel Innsbruck",
            "description": "A beautifully located business hotel right in the heart of the alps. Watch the sun rise over the scenic Inn valley while enjoying your morning coffee.",
            "address": {
                "@type": "PostalAddress",
                "streetAddress": "Technikerstrasse 21",
                "postalCode": "6020",
                "addressLocality": "Innsbruck",
                "addressRegion": "Tyrol",
                "addressCountry": "Austria",
            },
            "telephone": "+43 512 8000-0",
            "image": "../media/hotel_front.png",
            "starRating": {"@type": "Rating", "ratingValue": 4},
            "priceRange": "$100 - $240",
        },
    },
    {
        "id": "schema-org-hotel-eg-0361",
        "source_url": "https://schema.org/Hotel#eg-0361",
        "title": "ACME Hotel Innsbruck (Logo + Front View Image)",
        "input_html": (
            "<h1>ACME Hotel Innsbruck</h1>\n"
            "<img src=\"../media/logo.png\" alt=\"hotel logo\" />\n"
            "<span>A beautifully located business hotel right in the heart of the alps. "
            "Watch the sun rise over the scenic Inn valley while enjoying your morning coffee.</span>\n"
            "<img src=\"../media/hotel_front.png\" alt=\"Front view of the hotel\" />"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Hotel",
            "name": "ACME Hotel Innsbruck",
            "logo": "../media/logo.png",
            "description": "A beautifully located business hotel right in the heart of the alps. Watch the sun rise over the scenic Inn valley while enjoying your morning coffee.",
            "image": "../media/hotel_front.png",
        },
    },
    {
        "id": "schema-org-hotel-eg-4928b",
        "source_url": "https://schema.org/Hotel#eg-4928b",
        "title": "Hotel Example Florence (Registration Number CIN Identifier)",
        "input_html": (
            "<h1>Hotel Example</h1>\n"
            "<p>Piazza dell'Esempio 3, 50100 Florence, Italy</p>\n"
            "<p>Registration number (CIN): EXAMPLE-CIN-0002</p>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Hotel",
            "name": "Hotel Example",
            "address": {
                "@type": "PostalAddress",
                "streetAddress": "Piazza dell'Esempio 3",
                "postalCode": "50100",
                "addressLocality": "Florence",
                "addressCountry": "Italy",
            },
            "identifier": {
                "@type": "PropertyValue",
                "propertyID": "CIN",
                "value": "EXAMPLE-CIN-0002",
            },
        },
    },
]


def get_hotel_system_prompt() -> str:
    """Return a Schema.org V30.1 Hotel-trained grounding prompt for LLM extraction/enrichment."""
    lodging_props = ", ".join(
        k for k, v in HOTEL_PROPERTY_SPEC.items() if v["defined_on"] in ("LodgingBusiness", "LocalBusiness")
    )
    return (
        f"You are trained on Schema.org {SCHEMA_ORG_VERSION} ({SCHEMA_ORG_RELEASE_DATE}) Hotel ontology: "
        "Thing > Organization/Place > LocalBusiness > LodgingBusiness > Hotel. "
        f"Prioritize canonical LodgingBusiness & LocalBusiness properties ({lodging_props}), "
        "plus Organization/Place properties (address, telephone, email, logo, geo, hasMap, sameAs, "
        "identifier PropertyValue for registration/CIN numbers, smokingAllowed, openingHoursSpecification, "
        "amenityFeature LocationFeatureSpecification). Never invent unverified prices, ratings, or addresses."
    )


def export_training_jsonl(out_path: Union[str, Path]) -> Path:
    """Export Schema.org V30.1 Hotel fine-tuning / SFT JSONL dataset."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sys_prompt = get_hotel_system_prompt()
    lines: List[str] = []
    for ex in HOTEL_TRAINING_EXAMPLES:
        record = {
            "id": ex["id"],
            "source_url": ex["source_url"],
            "schema_version": SCHEMA_ORG_VERSION,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Convert this hotel HTML snippet into valid Schema.org JSON-LD:\n\n{ex['input_html']}"},
                {"role": "assistant", "content": json.dumps(ex["schema_jsonld"], ensure_ascii=False)},
            ],
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest
