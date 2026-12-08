"""Unit tests for SchemaCraft AI classifier, generator, and validator."""

import json
from engine.classifier import classify_page
from engine.generator import generate_page_schema
from engine.models import (
    AddressInfo,
    AttractionItem,
    FAQItem,
    ImageItem,
    PageExtract,
    SiteProfile,
    VenueItem,
)
from engine.validator import extract_graph_topology, validate_schema


def _sample_profile() -> SiteProfile:
    return SiteProfile(
        base_url="https://examplehotel.com/",
        site_name="Example Boutique Hotel",
        entity_type="Hotel",
        description="Luxury boutique hotel in downtown New Orleans.",
        telephone="+1-504-555-0100",
        email="concierge@examplehotel.com",
        sales_email="events@examplehotel.com",
        address=AddressInfo(
            street="100 Royal St",
            city="New Orleans",
            region="LA",
            postal_code="70130",
            country="US",
        ),
        hero_images=["https://examplehotel.com/hero.jpg"],
        booking_url="https://examplehotel.com/book",
    )


def test_classifier_page_types():
    base = "https://examplehotel.com/"
    assert classify_page("https://examplehotel.com/", base)[0] == "home"
    assert classify_page("https://examplehotel.com/amenities-experiences/", base)[0] == "amenities"
    assert classify_page("https://examplehotel.com/explore-hotels-near-smoothie-king-center/", base)[0] == "explore"
    assert classify_page("https://examplehotel.com/private-events/", base)[0] == "private_events"
    assert classify_page("https://examplehotel.com/gallery/", base)[0] == "gallery"


def test_generate_amenities_with_faqs():
    profile = _sample_profile()
    page = PageExtract(
        requested_url="https://examplehotel.com/amenities-experiences/",
        canonical_url="https://examplehotel.com/amenities-experiences/",
        page_type="amenities",
        tab_title="Amenities & Experiences Page Schema",
        title="Amenities - Example Boutique Hotel",
        meta_description="Explore complimentary services and amenities.",
        faqs=[
            FAQItem(question="Is Wi-Fi complimentary?", answer="Yes, complimentary Wi-Fi is included."),
            FAQItem(question="Do you allow pets?", answer="Yes, dogs under 25 lbs are welcome."),
        ],
    )
    res = generate_page_schema(profile, page)
    assert res.score >= 90
    assert "FAQPage" in res.generated_types
    assert "CollectionPage" in res.generated_types
    assert "BreadcrumbList" in res.generated_types
    # Ensure script_html parses cleanly as valid JSON
    raw_json = res.script_html.replace('<script type="application/ld+json">', "").replace("</script>", "").strip()
    parsed = json.loads(raw_json)
    assert len(parsed["@graph"]) >= 5


def test_generate_private_events_venues():
    profile = _sample_profile()
    page = PageExtract(
        requested_url="https://examplehotel.com/private-events/",
        canonical_url="https://examplehotel.com/private-events/",
        page_type="private_events",
        tab_title="Private Events Page Schema",
        title="Private Events",
        venues=[
            VenueItem(name="Board Room", description="Intimate executive boardroom.", capacity=8, floor_size_sqft=175),
            VenueItem(name="Hidden Bar", description="Cocktail bar and private dining lounge."),
        ],
    )
    res = generate_page_schema(profile, page)
    assert res.score >= 90
    assert "EventVenue" in res.generated_types
    assert len(res.graph_nodes) >= 6
    assert len(res.graph_edges) >= 4


def test_generate_gallery_and_explore():
    profile = _sample_profile()
    gal_page = PageExtract(
        requested_url="https://examplehotel.com/gallery/",
        canonical_url="https://examplehotel.com/gallery/",
        page_type="gallery",
        tab_title="Gallery Page Schema",
        images=[ImageItem(url="https://examplehotel.com/img1.jpg", name="Lobby", caption="Hotel lobby")],
    )
    gal_res = generate_page_schema(profile, gal_page)
    assert "ImageGallery" in gal_res.generated_types

    exp_page = PageExtract(
        requested_url="https://examplehotel.com/explore/",
        canonical_url="https://examplehotel.com/explore/",
        page_type="explore",
        tab_title="Explore Page Schema",
        attractions=[AttractionItem(name="French Quarter", description="Historic neighborhood.")],
    )
    exp_res = generate_page_schema(profile, exp_page)
    assert "TouristAttraction" in exp_res.generated_types


def test_validator_catches_dangling_id():
    bad = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "@id": "https://ex.com/#website", "publisher": {"@id": "https://ex.com/#missing"}},
            {"@type": "WebPage", "@id": "https://ex.com/#webpage"},
        ],
    }
    score, checks = validate_schema(bad)
    integrity = next(c for c in checks if "Cross-Reference" in c.name)
    assert not integrity.passed
    assert score < 100
    nodes, _ = extract_graph_topology(bad)
    assert len(nodes) == 2


def test_multitab_exporter_batches_and_html(monkeypatch):
    from unittest.mock import MagicMock

    from engine.exporter import (
        _build_definition_batch,
        _build_page_batch,
        export_to_google_doc,
        render_markdown_deck,
        render_multitab_html,
    )
    from engine.models import SiteAnalysisResult

    profile = _sample_profile()
    page1 = generate_page_schema(
        profile,
        PageExtract(
            requested_url="https://examplehotel.com/",
            canonical_url="https://examplehotel.com/",
            page_type="home",
            tab_title="Home Page Schema",
            title="Example Boutique Hotel",
        ),
    )
    page2 = generate_page_schema(
        profile,
        PageExtract(
            requested_url="https://examplehotel.com/amenities-experiences/",
            canonical_url="https://examplehotel.com/amenities/",
            redirected_from="https://examplehotel.com/amenities-experiences/",
            page_type="amenities",
            tab_title="Amenities Page Schema",
            faqs=[FAQItem(question="Breakfast included?", answer="Yes, daily continental breakfast.")],
        ),
    )
    analysis = SiteAnalysisResult(
        profile=profile,
        pages=[page1, page2],
        average_score=95,
        total_nodes=8,
        total_existing_types=0,
        total_generated_types=7,
    )

    def_ops = _build_definition_batch(analysis)
    assert any(op.get("op") == "insert-table" for op in def_ops)
    assert any(op.get("op") == "style-table" for op in def_ops)

    pg_ops = _build_page_batch(page2)
    assert any(op.get("op") == "insert-table" for op in pg_ops)
    assert any(op.get("op") == "horizontal-rule" for op in pg_ops)
    assert any(op.get("op") == "bullet-list" for op in pg_ops)
    assert any(op.get("text") == "Important Recommendations" for op in pg_ops)
    assert any("redirects (301)" in json.dumps(op) for op in pg_ops)

    md = render_markdown_deck(analysis)
    assert "Page Tabs Overview" in md
    assert "Amenities Page Schema" in md
    assert "### Important Recommendations" in md

    html_doc = render_multitab_html(analysis)
    assert "<!DOCTYPE html>" in html_doc
    assert "Home Page Schema" in html_doc
    assert "Amenities Page Schema" in html_doc
    assert "Important Recommendations" in html_doc

    monkeypatch.setattr("engine.export.gdocs.resolve_gdocs_bin", lambda: "/usr/local/bin/gdocs")
    calls = []

    def fake_run(cmd, capture_output=True, text=True, check=True):
        calls.append(cmd)
        res = MagicMock()
        if cmd[1:3] == ["mutate", "create"]:
            res.stdout = json.dumps({"id": "doc-123"})
        elif cmd[1:3] == ["mutate", "create-tab"]:
            idx = cmd[cmd.index("--index") + 1]
            res.stdout = json.dumps({"tabId": f"t.{idx}"})
        else:
            res.stdout = "{}"
        res.stderr = ""
        return res

    monkeypatch.setattr("engine.export.gdocs.subprocess.run", fake_run)
    out = export_to_google_doc(analysis, doc_title="Custom Title")
    assert out["doc_id"] == "doc-123"
    assert out["title"] == "Custom Title"
    assert len(out["tabs"]) == 2
    assert [t["title"] for t in out["tabs"]] == ["Home Page Schema", "Amenities Page Schema"]
    assert [t["tab_id"] for t in out["tabs"]] == ["t.0", "t.1"]
    assert any("--auto-fit-tables" in c for c in calls)

    out_with_def = export_to_google_doc(analysis, doc_title="With Definition", include_definition_tab=True)
    assert len(out_with_def["tabs"]) == 3
    assert [t["title"] for t in out_with_def["tabs"]] == ["Definition", "Home Page Schema", "Amenities Page Schema"]
    assert [t["tab_id"] for t in out_with_def["tabs"]] == ["t.0", "t.1", "t.2"]


def test_api_health_and_export_endpoints(monkeypatch):
    from fastapi.testclient import TestClient

    import app as studio_app

    client = TestClient(studio_app.app)
    monkeypatch.setattr(
        studio_app,
        "get_gdocs_status",
        lambda: {"available": True, "authenticated": False, "bin_path": "/bin/gdocs", "status_text": "Not logged in"},
    )
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["gdocs_available"] is True
    assert body["gdocs_authenticated"] is False
