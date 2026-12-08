"""Official Schema.org V30.1 & Google Search Central Rich Results training specifications and readiness auditor.

Grounded in:
- https://schema.org/ (V30.1 — 2026-09-16)
- https://developers.google.com/search/docs/appearance/structured-data/search-gallery
- https://search.google.com/test/rich-results
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple, Union

from .hotel_v30_1 import HOTEL_TRAINING_EXAMPLES, SCHEMA_ORG_RELEASE_DATE, SCHEMA_ORG_VERSION

GOOGLE_SEARCH_GALLERY_URL = "https://developers.google.com/search/docs/appearance/structured-data/search-gallery"
GOOGLE_RRT_URL = "https://search.google.com/test/rich-results"
SCHEMA_ORG_URL = "https://schema.org/"

# Authoritative Google Rich Results Test + Search Central Gallery feature requirements
GOOGLE_RICH_RESULTS_SPEC: Dict[str, Dict[str, Any]] = {
    "Article": {
        "feature": "Articles",
        "status": "active",
        "schema_types": ["Article", "NewsArticle", "BlogPosting"],
        "required": [],
        "recommended": ["author", "dateModified", "datePublished", "headline", "image"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/article",
    },
    "Breadcrumb": {
        "feature": "Breadcrumb",
        "status": "active",
        "schema_types": ["BreadcrumbList"],
        "required": ["itemListElement"],
        "nested_required": {"itemListElement": ["position", "name"]},
        "recommended": [],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/breadcrumb",
    },
    "Course": {
        "feature": "Course info / Course list",
        "status": "active",
        "schema_types": ["Course"],
        "required": ["name", "description", "provider"],
        "recommended": ["offers", "hasCourseInstance"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/course",
    },
    "Dataset": {
        "feature": "Dataset",
        "status": "active",
        "schema_types": ["Dataset"],
        "required": ["name", "description"],
        "recommended": ["creator", "distribution", "identifier", "sameAs", "license"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/dataset",
    },
    "DiscussionForum": {
        "feature": "Discussion forum",
        "status": "active",
        "schema_types": ["DiscussionForumPosting"],
        "required": ["author", "datePublished"],
        "recommended": ["headline", "text", "comment", "interactionStatistic", "dateModified"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/discussion-forum",
    },
    "Event": {
        "feature": "Event",
        "status": "active",
        "schema_types": ["Event", "MusicEvent", "SportsEvent", "BusinessEvent", "EducationEvent"],
        "required": ["location", "name", "startDate"],
        "recommended": ["description", "endDate", "eventAttendanceMode", "eventStatus", "image", "offers", "performer"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/event",
    },
    "FAQ": {
        "feature": "FAQ (Limited in Google Search; valid in Schema.org)",
        "status": "limited",
        "schema_types": ["FAQPage"],
        "required": ["mainEntity"],
        "recommended": [],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/faqpage",
    },
    "Hotel": {
        "feature": "Hotel & LodgingBusiness (V30.1)",
        "status": "active",
        "schema_types": ["Hotel", "LodgingBusiness", "Resort"],
        "required": ["name", "address"],
        "recommended": [
            "url",
            "telephone",
            "image",
            "checkinTime",
            "checkoutTime",
            "starRating",
            "petsAllowed",
            "priceRange",
            "amenityFeature",
            "geo",
        ],
        "docs_url": "https://schema.org/Hotel",
    },
    "VacationRental": {
        "feature": "Vacation rental",
        "status": "active",
        "schema_types": ["VacationRental"],
        "required": ["name", "identifier", "image", "containsPlace", "geo"],
        "recommended": ["address", "aggregateRating", "checkinTime", "checkoutTime"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/vacation-rental",
    },
    "ImageMetadata": {
        "feature": "Image metadata",
        "status": "active",
        "schema_types": ["ImageObject"],
        "required": ["contentUrl"],
        "recommended": ["creator", "creditText", "copyrightNotice", "license", "acquireLicensePage"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/image-license-metadata",
    },
    "JobPosting": {
        "feature": "Job posting",
        "status": "active",
        "schema_types": ["JobPosting"],
        "required": ["title", "description", "datePosted", "hiringOrganization", "jobLocation"],
        "recommended": ["employmentType", "baseSalary", "validThrough", "applicantLocationRequirements"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/job-posting",
    },
    "LocalBusiness": {
        "feature": "Local business",
        "status": "active",
        "schema_types": ["LocalBusiness", "Restaurant", "FoodEstablishment"],
        "required": ["name", "address"],
        "recommended": ["telephone", "url", "geo", "openingHoursSpecification", "priceRange", "aggregateRating"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/local-business",
    },
    "OnlineStore": {
        "feature": "Store / Merchant organization",
        "status": "active",
        "schema_types": ["OnlineStore", "Store"],
        "required": ["name", "url"],
        "recommended": ["logo", "telephone", "email", "address", "sameAs"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/organization",
    },
    "Organization": {
        "feature": "Organization (Brand Knowledge Panel)",
        "status": "active",
        "schema_types": ["Organization"],
        "required": [],
        "recommended": ["name", "url", "logo", "sameAs", "contactPoint", "address"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/organization",
    },
    "ProductSnippet": {
        "feature": "Product snippet & Merchant listing (V30.1)",
        "status": "active",
        "schema_types": ["Product"],
        "required": ["name"],
        "recommended": [
            "image",
            "offers",
            "aggregateRating",
            "review",
            "brand",
            "sku",
            "gtin",
            "description",
        ],
        "require_one_of": ["offers", "aggregateRating", "review"],
        "v30_1_properties": [
            "recycledContentPercentage",
            "isOftenBoughtWith",
            "hasDigitalProductPassport",
            "consumerNotice",
        ],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/product",
    },
    "ProfilePage": {
        "feature": "Profile page",
        "status": "active",
        "schema_types": ["ProfilePage"],
        "required": ["mainEntity"],
        "recommended": ["dateCreated", "dateModified"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/profile-page",
    },
    "QAPage": {
        "feature": "Q&A page",
        "status": "active",
        "schema_types": ["QAPage"],
        "required": ["mainEntity"],
        "recommended": [],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/qapage",
    },
    "Recipe": {
        "feature": "Recipe",
        "status": "active",
        "schema_types": ["Recipe"],
        "required": ["name", "image"],
        "recommended": [
            "author",
            "aggregateRating",
            "cookTime",
            "prepTime",
            "recipeIngredient",
            "recipeInstructions",
            "nutrition",
        ],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/recipe",
    },
    "SoftwareApp": {
        "feature": "Software app",
        "status": "active",
        "schema_types": ["SoftwareApplication", "MobileApplication", "WebApplication"],
        "required": ["name", "offers"],
        "recommended": ["aggregateRating", "applicationCategory", "operatingSystem"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/software-app",
    },
    "Video": {
        "feature": "Video",
        "status": "active",
        "schema_types": ["VideoObject"],
        "required": ["name", "description", "thumbnailUrl", "uploadDate"],
        "recommended": ["contentUrl", "duration", "embedUrl"],
        "docs_url": "https://developers.google.com/search/docs/appearance/structured-data/video",
    },
}

# Combined Rich Results + Schema.org V30.1 HTML -> JSON-LD SFT training corpus
RICH_RESULTS_TRAINING_EXAMPLES: List[Dict[str, Any]] = [
    {
        "id": "google-rrt-article-01",
        "source_url": "https://developers.google.com/search/docs/appearance/structured-data/article",
        "feature": "Articles",
        "input_html": (
            "<article><h1>How Structured Data Powers Rich Results</h1>"
            "<p>By <span class='author'>Jane Doe</span> · "
            "<time itemprop='datePublished' datetime='2026-09-16T08:00:00Z'>Sep 16, 2026</time></p>"
            "<img src='https://example.com/article-hero.jpg' alt='Rich Results diagram' />"
            "<p>Schema.org JSON-LD @graph connects authors, publishers, and headlines cleanly.</p></article>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": "How Structured Data Powers Rich Results",
            "image": ["https://example.com/article-hero.jpg"],
            "datePublished": "2026-09-16T08:00:00Z",
            "author": [{"@type": "Person", "name": "Jane Doe"}],
            "description": "Schema.org JSON-LD @graph connects authors, publishers, and headlines cleanly.",
        },
    },
    {
        "id": "google-rrt-product-v301-02",
        "source_url": "https://developers.google.com/search/docs/appearance/structured-data/product",
        "feature": "Product snippet & Merchant listing (V30.1)",
        "input_html": (
            "<h1>Eco-Friendly Smart Bottle</h1>"
            "<img src='https://example.com/photos/bottle.jpg' alt='Eco-Friendly Smart Bottle' />"
            "<p>SKU: SBT-12345 · GTIN: 01234567890123 · Brand: EcoLife</p>"
            "<p>Price: $39.99 USD · In Stock · Rated 4.8 out of 5 (142 reviews)</p>"
            "<p>Made with 85% recycled content.</p>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Eco-Friendly Smart Bottle",
            "image": ["https://example.com/photos/bottle.jpg"],
            "sku": "SBT-12345",
            "gtin": "01234567890123",
            "brand": {"@type": "Brand", "name": "EcoLife"},
            "recycledContentPercentage": 85,
            "offers": {
                "@type": "Offer",
                "priceCurrency": "USD",
                "price": 39.99,
                "availability": "https://schema.org/InStock",
            },
            "aggregateRating": {"@type": "AggregateRating", "ratingValue": 4.8, "bestRating": 5.0, "reviewCount": 142},
        },
    },
    {
        "id": "google-rrt-localbusiness-03",
        "source_url": "https://developers.google.com/search/docs/appearance/structured-data/local-business",
        "feature": "Local business",
        "input_html": (
            "<h1>The Study Restaurant & Bar</h1>"
            "<p>1100 14th St, Denver, CO 80202 · Phone: +1-303-228-1100</p>"
            "<p>Hours: Mon-Sun 07:00-22:00 · Price Range: $$$</p>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Restaurant",
            "name": "The Study Restaurant & Bar",
            "telephone": "+1-303-228-1100",
            "priceRange": "$$$",
            "openingHours": ["Mo-Su 07:00-22:00"],
            "address": {
                "@type": "PostalAddress",
                "streetAddress": "1100 14th St",
                "addressLocality": "Denver",
                "addressRegion": "CO",
                "postalCode": "80202",
                "addressCountry": "US",
            },
        },
    },
    {
        "id": "google-rrt-event-04",
        "source_url": "https://developers.google.com/search/docs/appearance/structured-data/event",
        "feature": "Event",
        "input_html": (
            "<h1>Denver Theatre District Gala</h1>"
            "<time datetime='2026-10-18T19:00:00-06:00'>October 18, 2026 at 7:00 PM</time>"
            "<p>Location: Hotel Teatro Ballroom, 1100 14th St, Denver, CO</p>"
            "<p>Tickets from $125 USD.</p>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "Event",
            "name": "Denver Theatre District Gala",
            "startDate": "2026-10-18T19:00:00-06:00",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {
                "@type": "Place",
                "name": "Hotel Teatro Ballroom",
                "address": "1100 14th St, Denver, CO",
            },
            "offers": {"@type": "Offer", "price": 125.0, "priceCurrency": "USD"},
        },
    },
    {
        "id": "google-rrt-profilepage-05",
        "source_url": "https://developers.google.com/search/docs/appearance/structured-data/profile-page",
        "feature": "Profile page",
        "input_html": (
            "<h1>Chef Alex Rivera</h1>"
            "<p>Executive Chef overseeing seasonal farm-to-table tasting menus.</p>"
            "<a href='https://instagram.com/chefalex'>Instagram</a>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "ProfilePage",
            "mainEntity": {
                "@type": "Person",
                "name": "Chef Alex Rivera",
                "description": "Executive Chef overseeing seasonal farm-to-table tasting menus.",
                "sameAs": ["https://instagram.com/chefalex"],
            },
        },
    },
    {
        "id": "google-rrt-video-06",
        "source_url": "https://developers.google.com/search/docs/appearance/structured-data/video",
        "feature": "Video",
        "input_html": (
            "<video poster='https://example.com/suite-tour-thumb.jpg' src='https://example.com/suite-tour.mp4'>"
            "<track kind='captions' />"
            "</video><h2>Chancellor Suite Video Walkthrough</h2>"
            "<time datetime='2026-09-01T10:00:00Z'>Sep 1, 2026</time>"
        ),
        "schema_jsonld": {
            "@context": "https://schema.org",
            "@type": "VideoObject",
            "name": "Chancellor Suite Video Walkthrough",
            "description": "Video tour showcasing the Chancellor Suite.",
            "thumbnailUrl": ["https://example.com/suite-tour-thumb.jpg"],
            "uploadDate": "2026-09-01T10:00:00Z",
            "contentUrl": "https://example.com/suite-tour.mp4",
        },
    },
]


def _value_present(val: Any) -> bool:
    if val is None or val == "" or val == []:
        return False
    if isinstance(val, dict) and not val:
        return False
    return True


def _node_types(node: Dict[str, Any]) -> Set[str]:
    t = node.get("@type")
    if isinstance(t, list):
        return {str(x) for x in t if x}
    if t:
        return {str(t)}
    return set()


def audit_rich_results_eligibility(schema_obj: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate a JSON-LD payload against Google Search Central & Rich Results Test specs."""
    graph = schema_obj.get("@graph")
    nodes = graph if isinstance(graph, list) else [schema_obj]

    feature_results: List[Dict[str, Any]] = []
    seen_pairs: Set[Tuple[str, str]] = set()

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        ntypes = _node_types(node)
        nid = str(node.get("@id") or f"node-{idx}")

        for key, spec in GOOGLE_RICH_RESULTS_SPEC.items():
            matched_types = ntypes & set(spec["schema_types"])
            if not matched_types:
                continue
            pair = (key, nid)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            missing_req: List[str] = []
            for req in spec.get("required", []):
                if not _value_present(node.get(req)):
                    missing_req.append(req)

            # Nested required fields on list properties (e.g., BreadcrumbList itemListElement)
            nested_rules = spec.get("nested_required", {})
            for list_key, nested_keys in nested_rules.items():
                items = node.get(list_key)
                if isinstance(items, list) and items:
                    first = items[0] if isinstance(items[0], dict) else {}
                    for nk in nested_keys:
                        if not _value_present(first.get(nk)):
                            missing_req.append(f"{list_key}[].{nk}")

            # At-least-one-of rules (e.g., Product requires review OR aggregateRating OR offers)
            one_of = spec.get("require_one_of", [])
            if one_of and not any(_value_present(node.get(k)) for k in one_of):
                missing_req.append(f"oneOf({', '.join(one_of)})")

            missing_rec: List[str] = [
                rec for rec in spec.get("recommended", []) if not _value_present(node.get(rec))
            ]

            eligible = len(missing_req) == 0
            status = (
                "valid"
                if eligible and not missing_rec
                else ("warnings" if eligible else "invalid")
            )
            feature_results.append({
                "key": key,
                "feature": spec["feature"],
                "feature_status": spec["status"],
                "status": status,
                "eligible": eligible,
                "matched_types": sorted(matched_types),
                "node_id": nid,
                "missing_required": missing_req,
                "missing_recommended": missing_rec,
                "docs_url": spec["docs_url"],
            })

    eligible_features = sorted({f["feature"] for f in feature_results if f["eligible"]})
    invalid_features = sorted({f["feature"] for f in feature_results if not f["eligible"]})
    warning_count = sum(len(f["missing_recommended"]) for f in feature_results)
    error_count = sum(len(f["missing_required"]) for f in feature_results)

    return {
        "search_gallery_url": GOOGLE_SEARCH_GALLERY_URL,
        "rich_results_test_url": GOOGLE_RRT_URL,
        "schema_org_version": SCHEMA_ORG_VERSION,
        "eligible_features": eligible_features,
        "invalid_features": invalid_features,
        "error_count": error_count,
        "warning_count": warning_count,
        "ready": bool(eligible_features) and error_count == 0,
        "detections": feature_results,
    }


def get_schema_master_system_prompt() -> str:
    """Return a master Schema.org V30.1 + Google Search Central Rich Results grounding prompt."""
    active_features = ", ".join(
        spec["feature"] for spec in GOOGLE_RICH_RESULTS_SPEC.values() if spec["status"] == "active"
    )
    return (
        f"You are trained on Schema.org {SCHEMA_ORG_VERSION} ({SCHEMA_ORG_RELEASE_DATE}) "
        f"and Google Search Central Structured Data / Rich Results Test specifications ({GOOGLE_RRT_URL}). "
        f"Active Rich Result targets: {active_features}. "
        "Emit linked JSON-LD @graph nodes with stable @id URIs, populate all Google-required and recommended "
        "fields present in the HTML (author, datePublished, dateModified, offers price/priceCurrency/availability, "
        "aggregateRating, address, geo, checkinTime, checkoutTime, starRating, thumbnailUrl, uploadDate), "
        "and NEVER fabricate values missing from the crawled page."
    )


def export_full_training_jsonl(out_path: Union[str, Path]) -> Path:
    """Export unified Schema.org V30.1 + Google Rich Results SFT fine-tuning JSONL dataset."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sys_prompt = get_schema_master_system_prompt()
    combined = [*RICH_RESULTS_TRAINING_EXAMPLES, *HOTEL_TRAINING_EXAMPLES]
    lines: List[str] = []
    for ex in combined:
        record = {
            "id": ex["id"],
            "source_url": ex["source_url"],
            "feature": ex.get("feature", "Hotel (V30.1)"),
            "schema_version": SCHEMA_ORG_VERSION,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": f"Convert this HTML into Google Rich Results & Schema.org V30.1 JSON-LD:\n\n{ex['input_html']}"},
                {"role": "assistant", "content": json.dumps(ex["schema_jsonld"], ensure_ascii=False)},
            ],
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest
