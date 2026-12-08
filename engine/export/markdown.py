"""Markdown deck, shared per-tab recommendations, and Google-Docs-importable HTML exporters."""

from __future__ import annotations

import html
import json
from typing import List

from ..models import PageSchemaResult, SiteAnalysisResult


def format_script_pretty(page: PageSchemaResult) -> str:
    """Ensure JSON-LD inside <script> is cleanly indented for readable monospace blocks."""
    raw = (page.script_html or "").strip()
    if page.schema_obj:
        pretty_json = json.dumps(page.schema_obj, indent=2, ensure_ascii=False)
        return f'<script type="application/ld+json">\n{pretty_json}\n</script>'
    return raw


_PAGE_TYPE_SUGGESTIONS = {
    "Home": [
        "Use a unified LodgingBusiness/Hotel + Organization node on the homepage as the root @id anchor (#organization / #hotel) referenced by every subpage.",
        "Add verified Schema.org V30.1 properties where factual on-site copy exists: checkinTime, checkoutTime, starRating (with official author), petsAllowed, priceRange, and amenityFeature.",
        "Include WebSite (@id #website) linked via publisher/about and GeoCoordinates + hasMap for local knowledge-panel precision.",
    ],
    "Hotel": [
        "Link this page's mainEntity directly to the site-wide Hotel @id rather than duplicating isolated Organization blocks.",
        "Populate Schema.org V30.1 LodgingBusiness fields when stated on page: numberOfRooms, checkinTime, checkoutTime, availableLanguage, and official starRating.",
    ],
    "Room": [
        "Upgrade beyond standalone BreadcrumbList markup by adding dedicated HotelRoom / Suite nodes linked via containsPlace on the parent Hotel.",
        "Include bed (BedDetails), occupancy (QuantitativeValue), floorSize, amenityFeature (LocationFeatureSpecification), and real Offer rates when displayed on the page.",
    ],
    "Service": [
        "Define a dedicated Service (or Restaurant / FoodEstablishment on dining & bar pages) referencing #organization as provider/parentOrganization.",
        "Expose areaServed, serviceType, and real Offer / Menu / openingHoursSpecification details so search engines understand bookable guest experiences.",
    ],
    "Event": [
        "Replace BreadcrumbList-only markup with EventVenue (maximumAttendeeCapacity, amenityFeature) and Event nodes for meetings, weddings, or private gatherings.",
        "Link organizer/location via @id back to #organization so group RFP and event pages reinforce the main brand graph.",
    ],
    "Location": [
        "Add Place / TouristAttraction or ItemList entities for featured neighborhood landmarks, transit stops, and attractions referenced on the page.",
        "Connect the page back to the parent property's PostalAddress, GeoCoordinates, and areaServed entities.",
    ],
    "About": [
        "Use AboutPage with mainEntity referencing the shared #organization / #hotel entity instead of bare breadcrumbs.",
        "Surface verifiable trust facts on the linked entity such as foundingDate, award, slogan, petsAllowed policy, or historical milestones.",
    ],
    "FAQ": [
        "Map every visible accordion or Q&A block 1:1 into FAQPage.mainEntity Question/acceptedAnswer nodes — omit any Q&A not rendered in HTML.",
    ],
    "Product": [
        "Pair Product with Offer (price, priceCurrency, availability, url) and verified AggregateRating/Review only when visible on the page.",
    ],
    "Article": [
        "Include Article/BlogPosting with headline, datePublished, dateModified, image, author (Person), and publisher (#organization).",
    ],
    "Contact": [
        "Use ContactPage referencing #organization plus structured ContactPoint (telephone, email, contactType, availableLanguage).",
    ],
    "Category": [
        "Use CollectionPage with an ItemList (@list / ListItem) referencing child room, product, or gallery items by URL and @id.",
    ],
    "Person": [
        "Include Person with jobTitle, image, sameAs, and worksFor -> #organization for leadership, chef, or concierge profiles.",
    ],
}


def build_page_recommendations(page: PageSchemaResult) -> List[str]:
    """Build concise, non-fabricated 'Important Recommendations' bullets for a page tab."""
    tips: List[str] = []
    ctype = page.canonical_type or page.page_type or "Service"

    # Flag thin existing markup (e.g., BreadcrumbList-only RankMath/Yoast placeholders)
    existing = set(page.existing_types or [])
    if existing == {"BreadcrumbList"} or (len(existing) <= 2 and "BreadcrumbList" in existing and ctype != "Home"):
        tips.append(
            f"Existing site markup only outputs {', '.join(sorted(existing))}; deploying the full @graph above elevates this tab into rich {ctype} entity schema."
        )
    elif not existing:
        tips.append(
            f"No existing JSON-LD was detected on this URL; implementing this {ctype} @graph establishes machine-readable entity coverage."
        )

    # Surface Google Rich Results readiness findings (search.google.com/test/rich-results)
    rrt = getattr(page, "rich_results_audit", None) or {}
    eligible = rrt.get("eligible_features") or []
    if eligible:
        tips.append(
            f"Google Rich Results Test eligible ({len(eligible)}): {', '.join(eligible[:5])}."
        )
    for det in (rrt.get("detections") or [])[:3]:
        if det.get("missing_required"):
            tips.append(
                f"Rich Result blocker ({det['feature']}): add required {', '.join(det['missing_required'][:3])}."
            )
        elif det.get("missing_recommended") and len(det["missing_recommended"]) <= 4:
            tips.append(
                f"Enhance {det['feature']} rich snippet: add recommended {', '.join(det['missing_recommended'][:3])}."
            )

    # Surface concrete missing fields recorded in needs_input
    for item in page.needs_input[:4]:
        tips.append(f"Add missing {item.schema_type}.{item.field} ({item.severity}): {item.reason}")

    # Surface any failed validator checks
    for chk in page.checks:
        if not chk.passed:
            tips.append(f"Fix validator {chk.severity} ({chk.name}): {chk.message}")

    # Append curated Schema.org V30.1 recommendations for the page type
    url_lower = (page.canonical_url or "").lower()
    if ctype == "Service" and any(k in url_lower for k in ("dining", "restaurant", "bar", "study", "menu")):
        tips.append(
            "Hospitality dining tip: include FoodEstablishment / Restaurant with servesCuisine, hasMenu URL, acceptsReservations, and openingHoursSpecification."
        )
    elif ctype == "Service" and any(k in url_lower for k in ("offer", "package", "deal", "group")):
        tips.append(
            "Hospitality offers tip: wrap bookable packages in Offer / OfferCatalog linked to the Hotel @id with validFrom, validThrough, and booking URL."
        )
    elif ctype == "About" and any(k in url_lower for k in ("dog", "pet")):
        tips.append(
            "Pet-friendly tip: confirm Hotel.petsAllowed = true and describe pet amenities/fees via amenityFeature (LocationFeatureSpecification)."
        )

    for rec in _PAGE_TYPE_SUGGESTIONS.get(ctype, _PAGE_TYPE_SUGGESTIONS["Service"]):
        if rec not in tips:
            tips.append(rec)

    # Deduplicate while preserving order and keep concise (max 6 bullets per tab)
    deduped: List[str] = []
    for tip in tips:
        if tip not in deduped:
            deduped.append(tip)
        if len(deduped) >= 6:
            break
    return deduped


def build_recommended_snippets(page: PageSchemaResult) -> List[Dict[str, Any]]:
    """Build copy-pasteable optional JSON-LD upgrade snippets to add for stronger Rich Results."""
    ctype = page.canonical_type or page.page_type or "Service"
    url = page.canonical_url
    missing_fields = {(m.schema_type, m.field) for m in page.needs_input}
    snippets: List[Dict[str, Any]] = []

    if ctype == "Product":
        if ("Product", "aggregateRating") not in missing_fields and not any(
            isinstance(n, dict) and n.get("@type") == "Product" and "aggregateRating" in n
            for n in page.schema_obj.get("@graph", [])
        ):
            snippets.append({
                "title": "Add Verified AggregateRating & Customer Review",
                "why": "Unlocks star ratings and Review snippets in Google Product Results (replace with verified on-page review totals only).",
                "jsonld": {
                    "aggregateRating": {
                        "@type": "AggregateRating",
                        "ratingValue": "<VERIFIED_RATING_VALUE>",
                        "bestRating": 5,
                        "reviewCount": "<VERIFIED_REVIEW_COUNT>",
                    }
                },
            })
        snippets.append({
            "title": "Add Google Merchant Shipping & Return Policy",
            "why": "Improves Google Merchant Listing eligibility under Offer with transparent shipping & return rules.",
            "jsonld": {
                "hasMerchantReturnPolicy": {
                    "@type": "MerchantReturnPolicy",
                    "applicableCountry": "US",
                    "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
                    "merchantReturnDays": 30,
                },
                "shippingDetails": {
                    "@type": "OfferShippingDetails",
                    "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "US"},
                },
            },
        })
    elif ctype in ("Home", "Hotel"):
        snippets.append({
            "title": "Add Official Star Rating & Check-In Window (Hotel V30.1)",
            "why": "Strengthens LodgingBusiness Knowledge Panel signals when verified on-site.",
            "jsonld": {
                "@type": "Rating",
                "ratingValue": "<OFFICIAL_STAR_RATING>",
                "bestRating": 5,
                "author": {"@type": "Organization", "name": "<RATING_BODY>"},
            },
        })
        if not any("SearchAction" in json.dumps(n) for n in page.schema_obj.get("@graph", [])):
            snippets.append({
                "title": "Add WebSite SearchAction (Sitelinks Search Box)",
                "why": "Enables Google Sitelinks Search Box when your domain supports ?q= site search.",
                "jsonld": {
                    "potentialAction": {
                        "@type": "SearchAction",
                        "target": {"@type": "EntryPoint", "urlTemplate": f"{url.rstrip('/')}/search?q={{search_term_string}}"},
                        "query-input": "required name=search_term_string",
                    }
                },
            })
    elif ctype == "Article":
        snippets.append({
            "title": "Add Author Profile & Companion FAQPage",
            "why": "Reinforces E-E-A-T author authority and structured Q&A coverage for AI answers.",
            "jsonld": {
                "author": {
                    "@type": "Person",
                    "name": "<AUTHOR_FULL_NAME>",
                    "url": "<AUTHOR_BIO_URL>",
                    "sameAs": ["<LINKEDIN_OR_X_URL>"],
                }
            },
        })
    elif ctype == "Category":
        snippets.append({
            "title": "Add OfferCatalog Linking Collection Items",
            "why": "Connects your category CollectionPage directly to featured Offer / Product URLs.",
            "jsonld": {
                "@type": "OfferCatalog",
                "name": page.title or page.tab_title,
                "url": url,
            },
        })
    else:
        snippets.append({
            "title": "Add Service Offer & Customer Action",
            "why": "Surfaces pricing expectations or inquiry booking links clearly to search engines.",
            "jsonld": {
                "@type": "Service",
                "url": url,
                "provider": {"@type": "Organization", "name": "<BRAND_NAME>"},
                "potentialAction": {"@type": "ReserveAction", "target": url},
            },
        })

    return snippets[:3]


def render_markdown_deck(analysis: SiteAnalysisResult, *, include_definition: bool = False) -> str:
    """Render the Schema Optimization deck in Markdown using the permanent tab-focused template."""
    p = analysis.profile
    lines: List[str] = [
        f"# {p.site_name or 'Website'} — Schema Optimization (Tab-Focused Pack)",
        "",
        f"**URL:** {p.base_url}  ",
        f"**Root Entity:** `{p.entity_type}` · **Tabs:** {len(analysis.pages)} · **Avg Score:** {analysis.average_score}/100 · **@graph Nodes:** {analysis.total_nodes}",
        "",
    ]

    if include_definition:
        lines.extend([
            "## Definition",
            "",
            "Schema markup helps search engines understand page entities, earn rich results, and connect every URL to your canonical brand graph.",
            "",
        ])

    lines.extend([
        "### Page Tabs Overview",
        "",
        "| Tab | Detected Type | Confidence | Score | Generated @types | Canonical URL |",
        "|---|---|---:|---:|---|---|",
    ])

    for page in analysis.pages:
        gtypes = ", ".join(page.generated_types) or "—"
        ctype = page.canonical_type or page.page_type
        conf_pct = f"{round(page.confidence * 100)}%"
        lines.append(f"| {page.tab_title} | `{ctype}` | {conf_pct} | {page.score}/100 | {gtypes} | {page.canonical_url} |")

    lines.extend(["", "---", ""])

    for page in analysis.pages:
        ctype = page.canonical_type or page.page_type
        conf_pct = f"{round(page.confidence * 100)}%"
        recs = build_page_recommendations(page)

        lines.append(f"## {page.tab_title}")
        lines.append("")
        lines.append(f"**URL:** {page.canonical_url}  ")
        lines.append(f"**Detected Type:** `{ctype}` ({conf_pct} confidence) · **Score:** {page.score}/100 · **Generated @types:** {', '.join(page.generated_types) or '—'}")
        if page.redirected_from:
            lines.append("")
            lines.append(f"> Note: `{page.redirected_from}` redirects (301) to `{page.canonical_url}`.")
        lines.extend(["", "---", "", "```html", format_script_pretty(page), "```", ""])
        if recs:
            lines.append("### Important Recommendations")
            lines.append("")
            for rec in recs:
                lines.append(f"- {rec}")
            lines.append("")
        addons = page.recommended_snippets or build_recommended_snippets(page)
        if addons:
            lines.append("### Suggested Additional Schema Code (Upgrade Snippets)")
            lines.append("")
            for sn in addons:
                lines.append(f"**{sn['title']}** — {sn['why']}")
                lines.append("")
                lines.append("```json")
                lines.append(json.dumps(sn["jsonld"], indent=2, ensure_ascii=False))
                lines.append("```")
                lines.append("")
        lines.extend(["---", ""])

    return "\n".join(lines)


def render_multitab_html(
    analysis: SiteAnalysisResult,
    doc_title: str = "",
    *,
    include_definition: bool = False,
) -> str:
    """Render a Google-Docs-importable multi-tab HTML pack starting directly with page tabs."""
    p = analysis.profile
    title = doc_title.strip() or f"{p.site_name or 'Website'} - Schema Optimization"
    esc = html.escape

    page_sections: List[str] = []
    for idx, pg in enumerate(analysis.pages):
        ctype = pg.canonical_type or pg.page_type
        conf_pct = f"{round(pg.confidence * 100)}%"
        recs = build_page_recommendations(pg)
        redirect_html = (
            f"<p class=\"callout\"><em>Note: {esc(pg.redirected_from)} redirects (301) to {esc(pg.canonical_url)}.</em></p>"
            if pg.redirected_from
            else ""
        )
        recs_html = (
            "<div class=\"recs-box\">"
            "<h2>Important Recommendations</h2>"
            "<ul>" + "".join(f"<li>{esc(r)}</li>" for r in recs) + "</ul>"
            "</div>"
            if recs
            else ""
        )
        addons = pg.recommended_snippets or build_recommended_snippets(pg)
        addons_html = (
            "<div class=\"recs-box\" style=\"border-left-color:#188038;margin-top:10px;\">"
            "<h2>Suggested Schema Code Additions</h2>"
            + "".join(
                f"<p style='margin:6px 0 4px;'><strong>{esc(sn['title'])}</strong> — {esc(sn['why'])}</p>"
                f"<pre><code>{esc(json.dumps(sn['jsonld'], indent=2, ensure_ascii=False))}</code></pre>"
                for sn in addons
            )
            + "</div>"
            if addons
            else ""
        )
        section_cls = "tab-section first-tab" if idx == 0 and not include_definition else "tab-section"
        page_sections.append(
            f"<section class=\"{section_cls}\">"
            f"<div class=\"tab-pill\">Tab {idx + 1} · {esc(ctype)} ({conf_pct}) · Score {pg.score}/100</div>"
            f"<h1>{esc(pg.tab_title)}</h1>"
            f"<p class=\"url-line\"><strong>URL:</strong> <a href=\"{esc(pg.canonical_url)}\">{esc(pg.canonical_url)}</a></p>"
            f"{redirect_html}"
            f"<table class=\"meta-table\">"
            f"<thead><tr><th>Canonical Type</th><th>Confidence</th><th>Score</th><th>Schema.org @types</th><th>@graph Topology</th></tr></thead>"
            f"<tbody><tr>"
            f"<td><code>{esc(ctype)}</code></td>"
            f"<td>{conf_pct}</td>"
            f"<td><strong>{pg.score}/100</strong></td>"
            f"<td>{esc(', '.join(pg.generated_types) or '—')}</td>"
            f"<td>{len(pg.graph_nodes)} nodes · {len(pg.graph_edges)} edges</td>"
            f"</tr></tbody>"
            f"</table>"
            f"<hr />"
            f"<pre><code>{esc(format_script_pretty(pg))}</code></pre>"
            f"{recs_html}"
            f"{addons_html}"
            f"</section>"
        )

    def_section = ""
    if include_definition:
        def_section = (
            f"<section>"
            f"<h1>{esc(title)}</h1>"
            f"<p><strong>URL:</strong> <a href=\"{esc(p.base_url)}\">{esc(p.base_url)}</a></p>"
            f"<h2>Definition</h2>"
            f"<p>Structured data connects every page URL into a unified Schema.org entity graph.</p>"
            f"</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{esc(title)}</title>
<style>
  body {{ font-family: Lato, Arial, sans-serif; color: #202124; max-width: 920px; margin: 32px auto; padding: 0 24px; line-height: 1.55; }}
  h1 {{ color: #1a1a1a; font-size: 23px; margin: 4px 0 8px; }}
  h2 {{ color: #1a1a1a; font-size: 15px; margin: 16px 0 8px; text-transform: uppercase; letter-spacing: 0.04em; }}
  hr {{ border: 0; border-top: 1px solid #dadce0; margin: 14px 0 16px; }}
  a {{ color: #1155cc; }}
  .tab-pill {{ display: inline-block; font-size: 11px; font-weight: 700; color: #1e4620; background: #e8f5e9; border: 1px solid #c8e6c9; border-radius: 999px; padding: 2px 10px; margin-bottom: 6px; }}
  .url-line {{ margin: 0 0 10px; font-size: 13.5px; }}
  .meta-table {{ width: 100%; border-collapse: collapse; margin: 10px 0 14px; font-size: 12.5px; }}
  .meta-table th, .meta-table td {{ border: 1px solid #dadce0; padding: 7px 10px; text-align: left; vertical-align: top; }}
  .meta-table th {{ background: #eef2f6; font-weight: 700; }}
  pre {{ background: #f8f9fa; border: 1px solid #dadce0; border-radius: 6px; padding: 14px 16px; font-family: 'Roboto Mono', monospace; font-size: 12px; overflow-x: auto; white-space: pre-wrap; }}
  .callout {{ background: #f1f3f4; padding: 9px 12px; border-left: 3px solid #3b556e; font-size: 13px; }}
  .recs-box {{ background: #f8fafc; border: 1px solid #d2e3fc; border-left: 4px solid #1a73e8; border-radius: 6px; padding: 12px 16px; margin-top: 14px; }}
  .recs-box ul {{ margin: 6px 0 0 18px; padding: 0; font-size: 13px; }}
  .recs-box li {{ margin-bottom: 5px; }}
  .tab-section {{ page-break-before: always; margin-top: 40px; }}
  .first-tab {{ page-break-before: auto; margin-top: 8px; }}
</style>
</head>
<body>
  {def_section}
  {"".join(page_sections)}
</body>
</html>
"""
