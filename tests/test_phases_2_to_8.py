"""Fixture-based tests for Phases 2-8: classifier, 13 builders, validator, enrich, exporters, API & CLI."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

import app as studio_app
from engine.builders import BUILDER_REGISTRY, build_page_graph, build_site_entity_graph
from engine.classifier import CANONICAL_PAGE_TYPES, classify_page_detailed
from engine.enrich import EnrichmentCache, HeuristicEnrichmentProvider, OpenAICompatibleProvider, enrich_page_content
from engine.export import (
    export_csv_audit,
    export_json_bundle,
    get_oauth_setup_guide,
    render_csv_audit,
    render_paste_snippet,
)
from engine.generator import generate_page_schema
from engine.models import AddressInfo, FAQItem, PageData, PriceItem, RatingItem, SiteAnalysisResult, SiteProfile
from engine.validator import validate_schema, validate_site_report


def _profile(entity_type: str = "LocalBusiness") -> SiteProfile:
    return SiteProfile(
        base_url="https://acme.example/",
        site_name="Acme Co",
        entity_type=entity_type,
        description="Official website of Acme Co.",
        logo="https://acme.example/logo.png",
        telephone="+1-555-010-2000",
        email="hello@acme.example",
        address=AddressInfo(street="10 Main St", city="Austin", region="TX", postal_code="78701", country="US"),
        same_as=["https://linkedin.com/company/acme"],
    )


def test_phase2_classifier_all_13_types_and_llm_fallback():
    cases = [
        ("https://acme.example/", "Home", "Home", {}),
        ("https://acme.example/about-us/", "About Us", "About", {}),
        ("https://acme.example/services/cloud/", "Cloud Services", "Service", {}),
        ("https://acme.example/products/kayak-pro/", "Kayak Pro", "Product", {"prices": [PriceItem(amount=499.0, currency="USD", raw_text="$499")], "visible_text": "Add to cart SKU 99"}),
        ("https://acme.example/blog/schema-guide/", "Schema Guide", "Article", {"visible_text": "Published yesterday 5 min read"}),
        ("https://acme.example/faq/", "FAQ", "FAQ", {"faqs": [FAQItem(question="Q1?", answer="A1"), FAQItem(question="Q2?", answer="A2")]}),
        ("https://acme.example/contact-us/", "Contact Us", "Contact", {}),
        ("https://acme.example/locations/austin/", "Austin Location", "Location", {}),
        ("https://acme.example/hotel/", "Grand Hotel", "Hotel", {}),
        ("https://acme.example/rooms/king-suite/", "King Suite", "Room", {}),
        ("https://acme.example/events/summit-2026/", "Annual Summit", "Event", {}),
        ("https://acme.example/categories/outdoor/", "Outdoor Collection", "Category", {}),
        ("https://acme.example/team/jane-doe/", "Jane Doe", "Person", {}),
    ]
    seen_types = set()
    for url, title, expected_ctype, extra in cases:
        page = PageData(requested_url=url, canonical_url=url, title=title, h1=title, **extra)
        res = classify_page_detailed(page, "https://acme.example/")
        assert res.canonical_type == expected_ctype, f"Expected {expected_ctype} for {url}, got {res.canonical_type}"
        assert 0.0 < res.confidence <= 1.0
        assert res.reasons
        seen_types.add(res.canonical_type)
    assert seen_types == set(CANONICAL_PAGE_TYPES)

    # Low-confidence page triggers LLM fallback
    ambig = PageData(requested_url="https://acme.example/x99/", canonical_url="https://acme.example/x99/", title="Untitled")
    llm_res = classify_page_detailed(
        ambig,
        "https://acme.example/",
        llm_classifier=lambda p: ("Article", "LLM detected editorial narrative"),
    )
    assert llm_res.canonical_type == "Article"
    assert llm_res.method == "llm"


def test_phase3_all_13_builders_never_fabricate_missing_fields():
    assert set(BUILDER_REGISTRY.keys()) == set(CANONICAL_PAGE_TYPES)
    prof = _profile("Hotel")

    # Product without price MUST NOT fabricate an Offer price; puts offers.price into needs_input
    prod_no_price = PageData(
        requested_url="https://acme.example/products/canoe/",
        canonical_url="https://acme.example/products/canoe/",
        title="Touring Canoe",
        h1="Touring Canoe",
        visible_text="Touring Canoe lightweight hull.",
    )
    schema_obj, script_html, cls, missing = build_page_graph(prof, prod_no_price)
    assert cls.canonical_type == "Product"
    assert "<script type=\"application/ld+json\">" in script_html
    prod_node = next(n for n in schema_obj["@graph"] if n.get("@type") == "Product")
    assert "offers" not in prod_node
    assert any(m.field == "offers.price" and m.schema_type == "Product" for m in missing)

    # Product WITH real extracted price and rating includes Offer + AggregateRating
    prod_with_price = prod_no_price.model_copy(update={
        "prices": [PriceItem(amount=850.0, currency="USD", raw_text="$850.00")],
        "ratings": [RatingItem(rating_value=4.9, best_rating=5.0, review_count=34)],
    })
    res = generate_page_schema(prof, prod_with_price)
    pnode = next(n for n in res.schema_obj["@graph"] if n.get("@type") == "Product")
    assert pnode["offers"]["price"] == 850.0
    assert pnode["aggregateRating"]["ratingValue"] == 4.9

    # Test every builder in registry produces valid @graph
    page_graphs = []
    for ctype in CANONICAL_PAGE_TYPES:
        sample = PageData(
            requested_url=f"https://acme.example/{ctype.lower()}/",
            canonical_url=f"https://acme.example/{ctype.lower()}/",
            title=f"{ctype} Title",
            h1=f"{ctype} Title",
            meta_description=f"{ctype} summary text.",
            visible_text=f"{ctype} Title summary text.",
            faqs=[FAQItem(question="Sample question?", answer="Sample factual answer.")] if ctype == "FAQ" else [],
        )
        cls_override = classify_page_detailed(sample, prof.base_url).model_copy(update={"canonical_type": ctype})
        g, _, _, _ = build_page_graph(prof, sample, classification=cls_override)
        assert g["@context"] == "https://schema.org"
        assert any(n.get("@type") == "Organization" for n in g["@graph"])
        assert any(n.get("@type") == "WebSite" for n in g["@graph"])
        page_graphs.append(g)

    merged = build_site_entity_graph(prof, page_graphs)
    ids = [n["@id"] for n in merged["@graph"] if "@id" in n]
    assert len(ids) == len(set(ids))  # deduplicated site-wide entity graph


def test_phase4_validator_checks_canonical_duplicates_and_content_match():
    page = PageData(
        requested_url="https://acme.example/products/paddle/",
        canonical_url="https://acme.example/products/paddle/",
        title="Carbon Paddle",
        h1="Carbon Paddle",
        visible_text="Carbon Paddle engineered for river touring.",
    )
    bad_graph = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "@id": "https://acme.example/#website", "name": "Acme", "url": "https://acme.example/"},
            {"@type": "WebSite", "@id": "https://acme.example/#website2", "name": "Acme2", "url": "https://acme.example/"},
            {"@type": "WebPage", "@id": "https://acme.example/wrong/#webpage", "name": "P", "url": "https://acme.example/wrong/"},
            {"@type": "Product", "@id": "https://acme.example/products/paddle/#prod", "name": "Unrelated Hallucinated Chainsaw"},
        ],
    }
    score, checks = validate_schema(bad_graph, page=page)
    assert score < 80
    by_name = {c.name: c for c in checks}
    assert by_name["@id Cross-Reference Integrity"].passed is False  # duplicate singleton WebSite
    assert by_name["Canonical URL Consistency"].passed is False
    assert by_name["Visible Content Match"].passed is False

    res = generate_page_schema(_profile(), page)
    site_rep = validate_site_report([res])
    assert site_rep["pages_count"] == 1
    assert site_rep["average_score"] == res.score


def test_phase5_enrich_provider_and_cache(tmp_path: Path):
    page = PageData(
        requested_url="https://acme.example/guide/",
        canonical_url="https://acme.example/guide/",
        title="Kayaking Guide",
        h1="Kayaking Safety Guide",
        headings={"h1": ["Kayaking Safety Guide"], "h2": ["Life Jackets", "River Currents"], "h3": []},
        paragraphs=["Always wear a USCG-approved personal flotation device on moving water."],
        visible_text="Kayaking Safety Guide Life Jackets River Currents Always wear a USCG-approved personal flotation device.",
    )
    cache = EnrichmentCache(cache_dir=tmp_path / "enrich_cache")
    r1 = enrich_page_content(page, provider=HeuristicEnrichmentProvider(), cache=cache)
    assert r1.cached is False
    assert "personal flotation device" in r1.description
    assert "Life Jackets" in r1.about

    # Second call hits disk/memory cache
    r2 = enrich_page_content(page, provider=HeuristicEnrichmentProvider(), cache=cache)
    assert r2.cached is True
    assert r2.description == r1.description

    # OpenAI-compatible provider via mock httpx.Client
    def mock_llm_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-secret-key"
        return httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "description": "Essential river safety guide.",
                            "about": ["Kayaking Safety"],
                            "mentions": ["USCG"],
                            "faqs": [{"question": "Is a PFD required?", "answer": "Always wear one on moving water."}],
                        })
                    }
                }]
            },
            request=request,
        )

    mock_client = httpx.Client(transport=httpx.MockTransport(mock_llm_handler))
    prov = OpenAICompatibleProvider(api_key="test-secret-key", model="gpt-test", client=mock_client)
    r3 = enrich_page_content(page, provider=prov, cache=EnrichmentCache())
    assert r3.description == "Essential river safety guide."
    assert len(r3.faqs) == 1


def test_phase6_exporters_jsonld_csv_and_oauth_guide(tmp_path: Path):
    prof = _profile()
    page = PageData(
        requested_url="https://acme.example/faq/",
        canonical_url="https://acme.example/faq/",
        page_type="faq",
        tab_title="FAQ Page Schema",
        title="Frequently Asked Questions",
        faqs=[FAQItem(question="How fast is shipping?", answer="Orders ship within 24 hours.")],
        visible_text="Frequently Asked Questions How fast is shipping Orders ship within 24 hours.",
    )
    res = generate_page_schema(prof, page)
    analysis = SiteAnalysisResult(
        profile=prof,
        pages=[res],
        average_score=res.score,
        total_nodes=len(res.graph_nodes),
        total_existing_types=0,
        total_generated_types=len(res.generated_types),
    )

    bundle = export_json_bundle(analysis, tmp_path / "out")
    assert Path(bundle["site_bundle"]).exists()
    assert len(bundle["page_files"]) == 1
    assert "<script type=\"application/ld+json\">" in render_paste_snippet(res)

    csv_text = render_csv_audit(analysis)
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0][0] == "tab_title"
    assert rows[1][1] == "https://acme.example/faq/"
    csv_path = export_csv_audit(analysis, tmp_path / "audit.csv")
    assert csv_path.exists()

    guide = get_oauth_setup_guide()
    assert len(guide["steps"]) >= 3


def test_phase7_background_crawl_override_and_unified_export(monkeypatch):
    pages_html = {
        "/robots.txt": (200, "User-agent: *\nAllow: /\n"),
        "/sitemap.xml": (404, ""),
        "/": (200, "<html><head><title>Acme Home</title></head><body><h1>Acme Co</h1><p>Welcome to Acme Co in Austin, TX.</p><a href='/faq/'>FAQ</a></body></html>"),
        "/faq/": (200, "<html><head><title>Acme FAQ</title></head><body><h1>FAQ</h1><details><summary>Do you ship nationwide?</summary><p>Yes, we ship to all 50 states daily.</p></details></body></html>"),
    }

    async def fake_crawl_detailed(target_urls, **kwargs):
        from engine.crawler import crawl_site_detailed as real_crawl

        def handler(request: httpx.Request) -> httpx.Response:
            status, body = pages_html.get(request.url.path or "/", (404, ""))
            return httpx.Response(status, text=body, request=request)

        return await real_crawl(target_urls, delay_s=0.0, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(studio_app, "crawl_site_detailed", fake_crawl_detailed)
    client = TestClient(studio_app.app)

    start = client.post("/api/crawl", json={"urls_text": "https://acme.example/", "max_pages": 5})
    assert start.status_code == 200
    job_id = start.json()["job_id"]

    job_data = {}
    for _ in range(30):
        jr = client.get(f"/api/jobs/{job_id}")
        assert jr.status_code == 200
        job_data = jr.json()
        if job_data["status"] == "completed":
            break
        time.sleep(0.05)

    assert job_data["status"] == "completed"
    assert len(job_data["analysis"]["pages"]) == 2

    pages_resp = client.get(f"/api/pages?job_id={job_id}")
    assert pages_resp.status_code == 200
    assert len(pages_resp.json()["pages"]) == 2

    # Override page type + title
    ovr = client.post("/api/pages/override", json={
        "job_id": job_id,
        "canonical_url": "https://acme.example/faq/",
        "canonical_type": "Service",
        "title": "Shipping Services & FAQ",
    })
    assert ovr.status_code == 200
    assert ovr.json()["page"]["canonical_type"] == "Service"

    # Unified export CSV & JSON
    csv_resp = client.post("/api/export", json={"job_id": job_id, "format": "csv"})
    assert csv_resp.status_code == 200
    assert "tab_title,canonical_url" in csv_resp.text

    json_resp = client.post("/api/export", json={"job_id": job_id, "format": "json"})
    assert json_resp.status_code == 200
    assert "site_entity_graph" in json_resp.json()


def test_hospitality_tab_titles_and_breadcrumb_upgrade_recommendation():
    from engine.export.markdown import build_page_recommendations

    base = "https://hotelteatro.example/"
    expected_tabs = [
        ("https://hotelteatro.example/rooms-suites/", "Rooms & Suites Page Schema"),
        ("https://hotelteatro.example/group-offers/", "Group Offers Page Schema"),
        ("https://hotelteatro.example/the-study/", "The Study Page Schema"),
        ("https://hotelteatro.example/gather/", "Gather Page Schema"),
        ("https://hotelteatro.example/history/", "History Page Schema"),
        ("https://hotelteatro.example/dog-friendly/", "Dog-Friendly Page Schema"),
        ("https://hotelteatro.example/local-area/", "Local Area Page Schema"),
    ]
    for url, tab in expected_tabs:
        cls = classify_page_detailed(PageData(requested_url=url, canonical_url=url, title=tab), base)
        assert cls.tab_title == tab

    prof = _profile("Hotel")
    thin_room = PageData(
        requested_url="https://hotelteatro.example/rooms-suites/",
        canonical_url="https://hotelteatro.example/rooms-suites/",
        page_type="rooms",
        tab_title="Rooms & Suites Page Schema",
        title="Rooms & Suites",
        existing_jsonld=[{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": []}],
        existing_types=["BreadcrumbList"],
    )
    res = generate_page_schema(prof, thin_room)
    recs = build_page_recommendations(res)
    assert any("BreadcrumbList" in r for r in recs)
    assert any("HotelRoom" in r or "Suite" in r for r in recs)
