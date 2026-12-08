"""Tests for Schema.org V30.1 + Google Search Central Rich Results training, extraction, and audit."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

import app as studio_app
from engine.crawler import extract_page_data
from engine.export.markdown import build_page_recommendations
from engine.generator import generate_page_schema
from engine.models import AddressInfo, SiteAnalysisResult, SiteProfile
from engine.validator import validate_schema
from engine.vocab import (
    GOOGLE_RICH_RESULTS_SPEC,
    RICH_RESULTS_TRAINING_EXAMPLES,
    SCHEMA_ORG_VERSION,
    audit_rich_results_eligibility,
    export_full_training_jsonl,
)


def test_google_search_gallery_spec_completeness():
    expected_keys = {
        "Article",
        "Breadcrumb",
        "Course",
        "Dataset",
        "DiscussionForum",
        "Event",
        "FAQ",
        "Hotel",
        "VacationRental",
        "ImageMetadata",
        "JobPosting",
        "LocalBusiness",
        "Organization",
        "ProductSnippet",
        "ProfilePage",
        "QAPage",
        "Recipe",
        "SoftwareApp",
        "Video",
    }
    assert expected_keys.issubset(set(GOOGLE_RICH_RESULTS_SPEC.keys()))
    assert len(RICH_RESULTS_TRAINING_EXAMPLES) >= 6


def test_rich_metadata_extraction_and_builders_zero_fabrication():
    profile = SiteProfile(
        base_url="https://store.example/",
        site_name="EcoLife Store",
        entity_type="LocalBusiness",
        logo="https://store.example/logo.png",
        address=AddressInfo(street="100 Green Way", city="Portland", region="OR", postal_code="97201", country="US"),
    )

    product_html = """<!DOCTYPE html>
    <html lang="en-GB">
    <head>
      <title>Bamboo Flask</title>
      <meta name="description" content="Insulated bamboo flask built for trail hydration." />
      <meta property="og:image" content="https://store.example/flask.jpg" />
    </head>
    <body>
      <h1>Bamboo Flask</h1>
      <p>SKU: BMB-404 · GTIN: 01234567890123 · Brand: EcoLife</p>
      <p>Price: $34.50 USD · In Stock · Rated 4.9 out of 5 based on 88 reviews.</p>
    </body>
    </html>"""
    p_page = extract_page_data(product_html, "https://store.example/products/bamboo-flask/", "https://store.example/")
    assert p_page.in_language == "en-GB"
    assert p_page.sku == "BMB-404"
    assert p_page.gtin == "01234567890123"
    assert p_page.brand_name == "EcoLife"
    assert p_page.availability == "https://schema.org/InStock"

    p_res = generate_page_schema(profile, p_page)
    prod_node = next(n for n in p_res.schema_obj["@graph"] if n.get("@type") == "Product")
    assert prod_node["sku"] == "BMB-404"
    assert prod_node["gtin"] == "01234567890123"
    assert prod_node["brand"] == {"@type": "Brand", "name": "EcoLife"}
    assert prod_node["offers"]["availability"] == "https://schema.org/InStock"
    assert "Product snippet & Merchant listing (V30.1)" in p_res.rich_results_audit["eligible_features"]

    article_html = """<!DOCTYPE html>
    <html lang="en">
    <head>
      <title>Schema V30.1 Field Guide</title>
      <meta name="author" content="Alex Rivera" />
      <meta property="article:published_time" content="2026-09-18T09:00:00Z" />
      <meta property="article:modified_time" content="2026-09-20T12:00:00Z" />
      <meta property="og:image" content="https://store.example/guide.jpg" />
    </head>
    <body>
      <h1>Schema V30.1 Field Guide</h1>
      <video poster="https://store.example/poster.jpg" src="https://store.example/demo.mp4"></video>
      <p>Published Sep 18, 2026 · 4 min read. Practical guidance for rich results readiness.</p>
    </body>
    </html>"""
    a_page = extract_page_data(article_html, "https://store.example/blog/schema-guide/", "https://store.example/")
    assert a_page.author_name == "Alex Rivera"
    assert a_page.date_published == "2026-09-18T09:00:00Z"
    assert a_page.date_modified == "2026-09-20T12:00:00Z"
    assert len(a_page.videos) == 1

    a_res = generate_page_schema(profile, a_page)
    art_node = next(n for n in a_res.schema_obj["@graph"] if n.get("@type") == "Article")
    assert art_node["author"] == [{"@type": "Person", "name": "Alex Rivera"}]
    assert art_node["datePublished"] == "2026-09-18T09:00:00Z"
    assert art_node["dateModified"] == "2026-09-20T12:00:00Z"
    assert not any(m.field in ("datePublished", "author") for m in a_res.needs_input)
    recs = build_page_recommendations(a_res)
    assert any("Google Rich Results Test eligible" in r for r in recs)


def test_audit_rich_results_catches_errors_and_training_export(tmp_path: Path):
    incomplete_event = {
        "@context": "https://schema.org",
        "@type": "Event",
        "name": "Missing Date Event",
    }
    audit = audit_rich_results_eligibility(incomplete_event)
    assert audit["error_count"] >= 2  # location + startDate missing
    assert "Event" in audit["invalid_features"]

    score, checks = validate_schema(incomplete_event)
    assert any(c.name == "Google Rich Results Readiness" and not c.passed for c in checks)

    out_jsonl = export_full_training_jsonl(tmp_path / "full_train.jsonl")
    lines = out_jsonl.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) >= 9
    first = json.loads(lines[0])
    assert first["schema_version"] == SCHEMA_ORG_VERSION
    assert len(first["messages"]) == 3

    client = TestClient(studio_app.app)
    vocab_resp = client.get("/api/vocab/rich-results")
    assert vocab_resp.status_code == 200
    vbody = vocab_resp.json()
    assert vbody["feature_count"] >= 19
    assert "rich_results_test" in vbody["sources"]

    jsonl_resp = client.get("/api/vocab/training.jsonl")
    assert jsonl_resp.status_code == 200
    assert len(jsonl_resp.text.strip().splitlines()) >= 9

    val_resp = client.post("/api/validate", json={"raw_jsonld": json.dumps(incomplete_event)})
    assert val_resp.status_code == 200
    assert val_resp.json()["rich_results"]["error_count"] >= 2


def test_deep_schema_builders_search_action_speakable_video_and_addons():
    from engine.crawler import build_site_profile
    from engine.export import render_markdown_deck

    home_html = """<!DOCTYPE html>
    <html><head><title>Peak Gear Store</title><meta name="keywords" content="kayaks, paddles" /></head>
    <body>
      <h1>Peak Gear Store</h1>
      <form action="/search"><input name="q" /></form>
      <a href="tel:+15550199">(555) 0199</a>
      <a href="/products/touring-kayak/">Touring Kayak</a>
      <p>Add to cart kayaks and dry bags.</p>
    </body></html>"""

    cat_html = """<!DOCTYPE html>
    <html><head><title>Kayaks Collection</title></head>
    <body>
      <h1>Kayaks</h1>
      <a href="/products/touring-kayak/">Touring Kayak Pro</a>
      <a href="/products/river-kayak/">River Kayak Lite</a>
      <video poster="https://peak.example/vthumb.jpg" src="https://peak.example/tour.mp4"></video>
      <time itemprop="datePublished" datetime="2026-09-20T10:00:00Z">Sep 20, 2026</time>
    </body></html>"""

    home_pg = extract_page_data(home_html, "https://peak.example/", "https://peak.example/")
    cat_pg = extract_page_data(cat_html, "https://peak.example/collections/kayaks/", "https://peak.example/")
    assert len(cat_pg.collection_links) == 2

    prof = build_site_profile("https://peak.example/", [home_pg, cat_pg], raw_home_html=home_html)
    assert "{search_term_string}" in prof.search_action_url

    cat_res = generate_page_schema(prof, cat_pg)
    ws_node = next(n for n in cat_res.schema_obj["@graph"] if n.get("@type") == "WebSite")
    wp_node = next(n for n in cat_res.schema_obj["@graph"] if n.get("@type") == "CollectionPage")
    il_node = next(n for n in cat_res.schema_obj["@graph"] if n.get("@type") == "ItemList")
    assert ws_node["potentialAction"]["@type"] == "SearchAction"
    assert wp_node["speakable"]["@type"] == "SpeakableSpecification"
    assert il_node["itemListElement"][0]["url"] == "https://peak.example/products/touring-kayak/"
    assert any(n.get("@type") == "VideoObject" for n in cat_res.schema_obj["@graph"])
    assert len(cat_res.recommended_snippets) >= 1

    analysis = SiteAnalysisResult(
        profile=prof,
        pages=[cat_res],
        average_score=cat_res.score,
        total_nodes=len(cat_res.graph_nodes),
        total_existing_types=0,
        total_generated_types=len(cat_res.generated_types),
    )
    md = render_markdown_deck(analysis)
    assert "### Suggested Additional Schema Code" in md
