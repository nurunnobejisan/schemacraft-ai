"""Tests for Schema.org V30.1 + Google Search Central Rich Results training, extraction, and audit."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

import app as studio_app
from engine.crawler import extract_page_data
from engine.export.markdown import build_page_recommendations
from engine.generator import generate_page_schema
from engine.models import AddressInfo, SiteProfile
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
