"""Tests for Schema.org V30.1 (2026-09-16) Hotel vocabulary, extraction, validation, and training JSONL."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

import app as studio_app
from engine.crawler import build_site_profile, extract_page_data
from engine.generator import generate_page_schema
from engine.validator import validate_schema
from engine.vocab import (
    HOTEL_ALLOWED_PROPERTIES,
    HOTEL_PROPERTY_SPEC,
    HOTEL_TRAINING_EXAMPLES,
    SCHEMA_ORG_RELEASE_DATE,
    SCHEMA_ORG_VERSION,
    export_training_jsonl,
)


def test_hotel_v30_1_spec_completeness():
    assert SCHEMA_ORG_VERSION == "V30.1"
    assert SCHEMA_ORG_RELEASE_DATE == "2026-09-16"
    classes = {v["defined_on"] for v in HOTEL_PROPERTY_SPEC.values()}
    assert classes == {"LodgingBusiness", "LocalBusiness", "Organization", "Place", "Thing"}
    for key in (
        "amenityFeature", "availableLanguage", "checkinTime", "checkoutTime",
        "numberOfRooms", "petsAllowed", "starRating", "currenciesAccepted",
        "floorLevel", "openingHours", "paymentAccepted", "priceRange",
        "companyRegistration", "iso6523Code", "smokingAllowed", "tourBookingPage",
        "identifier", "sameAs", "mainEntityOfPage",
    ):
        assert key in HOTEL_ALLOWED_PROPERTIES
    assert len(HOTEL_TRAINING_EXAMPLES) == 3


def test_extract_and_build_official_hotel_examples():
    # Official Schema.org Example 1: ACME Hotel Innsbruck
    html_ex1 = """<!DOCTYPE html>
    <html lang="en">
    <head><title>ACME Hotel Innsbruck</title></head>
    <body>
      <h1>ACME Hotel Innsbruck</h1>
      <p>A beautifully located business hotel right in the heart of the alps. Non-smoking property.</p>
      <p>Phone: +43 512 8000-0</p>
      <p>Star rating: ****</p>
      <p>Room rates: $100 - $240</p>
      <p>Check-in: 3:00 PM | Check-out: 11:00 AM</p>
      <p>Hours: Mo-Su 00:00-24:00</p>
      <p>Registration number (CIN): EXAMPLE-CIN-0002</p>
      <img src="/media/hotel_front.png" alt="Front view of the hotel" />
    </body>
    </html>"""

    page = extract_page_data(html_ex1, "https://acmehotel.example/", "https://acmehotel.example/")
    profile = build_site_profile("https://acmehotel.example/", [page], raw_home_html=html_ex1)
    profile.entity_type = "Hotel"

    assert profile.star_rating == 4.0
    assert profile.price_range == "$100 - $240"
    assert profile.registration_cin == "EXAMPLE-CIN-0002"
    assert profile.checkin_time == "3:00 PM"
    assert profile.checkout_time == "11:00 AM"
    assert profile.smoking_allowed is False
    assert profile.available_languages == ["en"]
    assert "+43 512 8000-0" in profile.telephone

    res = generate_page_schema(profile, page)
    hotel_node = next(n for n in res.schema_obj["@graph"] if n.get("@type") == "Hotel")
    assert hotel_node["starRating"] == {"@type": "Rating", "ratingValue": 4.0, "bestRating": 5}
    assert hotel_node["identifier"] == {"@type": "PropertyValue", "propertyID": "CIN", "value": "EXAMPLE-CIN-0002"}
    assert hotel_node["priceRange"] == "$100 - $240"
    assert hotel_node["smokingAllowed"] is False
    assert hotel_node["availableLanguage"] == ["en"]


def test_validator_flags_unknown_hotel_property():
    bad = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "@id": "https://h.example/#website", "name": "H", "url": "https://h.example/"},
            {"@type": "Hotel", "@id": "https://h.example/#hotel", "name": "H", "url": "https://h.example/", "madeUpProp": "x"},
        ],
    }
    _, checks = validate_schema(bad)
    vcheck = next(c for c in checks if "V30.1 Hotel Vocabulary" in c.name)
    assert vcheck.passed is False
    assert "madeUpProp" in vcheck.message


def test_training_jsonl_export_and_api_vocab_endpoint(tmp_path: Path):
    out = export_training_jsonl(tmp_path / "hotel_v30_1.jsonl")
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    first = json.loads(lines[0])
    assert first["schema_version"] == "V30.1"
    assert [m["role"] for m in first["messages"]] == ["system", "user", "assistant"]

    client = TestClient(studio_app.app)
    resp = client.get("/api/vocab/hotel")
    assert resp.status_code == 200
    body = resp.json()
    assert body["schema_org_version"] == "V30.1"
    assert body["property_count"] >= 90
    assert "starRating" in body["properties"]
