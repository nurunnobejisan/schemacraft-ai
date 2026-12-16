"""Tests for Before/After PPTX, HTML Slides, PNG scorecard rendering, and Google Slides export."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from pptx import Presentation

import app as studio_app
from engine.export import (
    export_before_after_pptx,
    export_to_google_slides,
    render_before_after_ppt_html,
    summarize_before_after,
)
from engine.export.cards import render_rich_results_card_png, render_schema_validator_card_png
from engine.generator import generate_page_schema
from engine.models import AddressInfo, FAQItem, PageData, SiteAnalysisResult, SiteProfile


def _sample_analysis() -> SiteAnalysisResult:
    prof = SiteProfile(
        base_url="https://hotelteatro.example/",
        site_name="Hotel Teatro",
        entity_type="Hotel",
        logo="https://hotelteatro.example/logo.png",
        telephone="+1-303-228-1100",
        address=AddressInfo(street="1100 14th St", city="Denver", region="CO", postal_code="80202", country="US"),
    )
    home = generate_page_schema(
        prof,
        PageData(
            requested_url="https://hotelteatro.example/",
            canonical_url="https://hotelteatro.example/",
            page_type="home",
            tab_title="Home Page Schema",
            title="Hotel Teatro",
            existing_jsonld=[{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": []}],
            existing_types=["BreadcrumbList"],
        ),
    )
    rooms = generate_page_schema(
        prof,
        PageData(
            requested_url="https://hotelteatro.example/rooms-suites/",
            canonical_url="https://hotelteatro.example/rooms-suites/",
            page_type="rooms",
            tab_title="Rooms & Suites Page Schema",
            title="Rooms & Suites",
            faqs=[FAQItem(question="What time is check-in?", answer="Check-in starts at 4:00 PM.")],
        ),
    )
    return SiteAnalysisResult(
        profile=prof,
        pages=[home, rooms],
        average_score=94,
        total_nodes=10,
        total_existing_types=1,
        total_generated_types=7,
    )


def test_cards_and_before_after_pptx_and_html(tmp_path: Path):
    analysis = _sample_analysis()
    summary = summarize_before_after(analysis.pages[0])
    assert summary["slide_base_name"] == "Home Page"
    assert "BreadcrumbList" in summary["before_summary"]
    assert "search.google.com/test/rich-results/result?url=" in summary["rrt_url"]
    assert "validator.schema.org/#url=" in summary["validator_url"]

    b_png = render_rich_results_card_png(summary["before_audit"], tmp_path / "b.png")
    v_png = render_schema_validator_card_png(analysis.pages[0].schema_obj, analysis.pages[0].canonical_url, tmp_path / "v.png")
    assert b_png.exists() and b_png.stat().st_size > 1000
    assert v_png.exists() and v_png.stat().st_size > 1000

    pptx_path = export_before_after_pptx(
        analysis,
        tmp_path / "deck.pptx",
        doc_url="https://docs.google.com/document/d/doc-1/edit",
        doc_tabs=[{"title": "Home Page Schema", "url": "https://docs.google.com/document/d/doc-1/edit?tab=t.0"}],
    )
    assert pptx_path.exists()
    prs = Presentation(str(pptx_path))
    # Cover + Definition + Executive Summary + 2 * 2 Before/After + Questions? = 8 slides
    assert len(prs.slides) == 8

    slide_texts = ["\n".join(sh.text for sh in s.shapes if sh.has_text_frame) for s in prs.slides]
    assert "Hotel Teatro" in slide_texts[0]
    assert "Definition" in slide_texts[1]
    assert "Executive Summary" in slide_texts[2]
    assert "Home Page (Before)" in slide_texts[3]
    assert "Home Page (After)" in slide_texts[4]
    assert "Rooms & Suites Page (Before)" in slide_texts[5]
    assert "Rooms & Suites Page (After)" in slide_texts[6]
    assert "Questions?" in slide_texts[7]

    html_ppt = render_before_after_ppt_html(analysis)
    assert "data:image/png;base64," in html_ppt
    assert "Home Page (Before)" in html_ppt
    assert "Home Page (After)" in html_ppt
    assert "Questions?" in html_ppt


def test_google_slides_cli_exporter_and_api_endpoints(monkeypatch):
    analysis = _sample_analysis()
    monkeypatch.setattr("engine.export.gslides.resolve_gslides_bin", lambda: "/usr/local/bin/gslides")
    calls = []
    slide_counter = {"n": 0}

    def fake_run(cmd, capture_output=True, text=True, check=True):
        calls.append(cmd)
        res = MagicMock()
        if cmd[1:3] == ["mutate", "create"]:
            res.stdout = json.dumps({"id": "pres-999"})
        elif cmd[1:3] == ["readonly", "list-slides"]:
            res.stdout = json.dumps([{"objectId": "cover-0"}])
        elif cmd[1:3] == ["mutate", "add-slide"]:
            slide_counter["n"] += 1
            res.stdout = json.dumps({"slideId": f"s-{slide_counter['n']}"})
        else:
            res.stdout = "{}"
        res.stderr = ""
        return res

    monkeypatch.setattr("engine.export.gslides.subprocess.run", fake_run)
    out = export_to_google_slides(analysis, doc_title="Hotel Teatro Deck")
    assert out["presentation_id"] == "pres-999"
    assert len(out["slides"]) == 7
    assert any(c[1:3] == ["mutate", "insert-image-from-file"] for c in calls)

    client = TestClient(studio_app.app)
    resp_pptx = client.post("/api/export/pptx", json={"analysis": analysis.model_dump(), "doc_title": "Deck"})
    assert resp_pptx.status_code == 200
    assert resp_pptx.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    assert len(resp_pptx.content) > 5000

    resp_html = client.post("/api/export/ppt-html", json={"analysis": analysis.model_dump()})
    assert resp_html.status_code == 200
    assert "Home Page (Before)" in resp_html.text

    monkeypatch.setattr(studio_app, "resolve_gslides_bin", lambda: "/usr/local/bin/gslides")
    monkeypatch.setattr(studio_app, "export_to_google_slides", lambda *a, **kw: out)
    resp_gs = client.post("/api/export/gslides", json={"analysis": analysis.model_dump()})
    assert resp_gs.status_code == 200
    assert resp_gs.json()["presentation_id"] == "pres-999"


def test_ecommerce_store_no_hotel_pollution_and_unique_product_slides():
    from engine.crawler import build_site_profile, extract_page_data, is_asset_url
    from engine.export.cards import assign_unique_slide_names

    assert is_asset_url("https://mountainmanoutdoors.com/agents.md") is True
    assert is_asset_url("https://mountainmanoutdoors.com/llms.txt") is True

    home_html = "<html><head><title>Canoes, Kayaks & More – Mountainmanoutdoors.com Store</title></head><body><h1>Mountainman Store</h1><p>Add to cart kayaks and outdoor gear.</p></body></html>"
    p1_html = "<html><head><title>Patagonia Men's Down Sweater – Mountainmanoutdoors</title></head><body><h1>Patagonia Men's Down Sweater</h1><p>Price: $279.00 USD · In Stock</p></body></html>"
    p2_html = "<html><head><title>Yakima EXO GearLocker – Mountainmanoutdoors</title></head><body><h1>Yakima EXO GearLocker</h1><p>Price: $599.00 USD · In Stock</p></body></html>"

    home = extract_page_data(home_html, "https://mountainmanoutdoors.com/", "https://mountainmanoutdoors.com/")
    p1 = extract_page_data(p1_html, "https://mountainmanoutdoors.com/products/patagonia-down-sweater/", "https://mountainmanoutdoors.com/")
    p2 = extract_page_data(p2_html, "https://mountainmanoutdoors.com/products/yakima-exo-gearlocker/", "https://mountainmanoutdoors.com/")

    profile = build_site_profile("https://mountainmanoutdoors.com/", [home, p1, p2], raw_home_html=home_html)
    assert profile.entity_type == "Store"

    res_home = generate_page_schema(profile, home)
    res_p1 = generate_page_schema(profile, p1)
    res_p2 = generate_page_schema(profile, p2)

    assert "Hotel" not in res_home.generated_types
    assert "Store" in res_home.generated_types
    assert res_home.rich_results_audit["error_count"] == 0

    names = assign_unique_slide_names([res_home, res_p1, res_p2])
    assert names == ["Home Page", "Patagonia Men's Down Sweater", "Yakima EXO GearLocker"]
