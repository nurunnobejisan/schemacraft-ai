"""Phase 1 unit & integration tests for the master crawler (engine/crawler.py)."""

import asyncio
import json

import httpx

from engine.crawler import (
    crawl_site,
    crawl_site_detailed,
    extract_page_data,
    is_asset_url,
    normalize_url,
)
from engine.models import PageData


def test_url_normalization_and_asset_filtering():
    assert normalize_url("https://Example.COM/Rooms?utm_source=google&id=42&fbclid=xyz#top") == (
        "https://example.com/Rooms/?id=42"
    )
    assert normalize_url("example.com/about") == "https://example.com/about/"
    assert normalize_url("https://example.com/image.jpg?gclid=123") == "https://example.com/image.jpg"

    assert is_asset_url("https://example.com/brochure.pdf") is True
    assert is_asset_url("https://example.com/static/app.js") is True
    assert is_asset_url("https://example.com/wp-login.php") is True
    assert is_asset_url("https://example.com/about/") is False


def test_extract_page_data_all_phase1_signals():
    html = """<!DOCTYPE html>
    <html>
    <head>
      <title>Deluxe Ocean Suite - Coastline Hotel</title>
      <meta name="description" content="Spacious suite overlooking the bay with private balcony." />
      <link rel="canonical" href="https://coastline.example/rooms/ocean-suite/" />
      <script type="application/ld+json">
        {"@context": "https://schema.org", "@type": "Hotel", "name": "Coastline Hotel", "openingHours": "Mo-Su 00:00-24:00"}
      </script>
      <script type="application/ld+json">{ bad json here </script>
    </head>
    <body>
      <nav aria-label="Breadcrumb">
        <a href="/">Home</a> / <a href="/rooms/">Rooms</a> / <span>Ocean Suite</span>
      </nav>
      <h1>Deluxe Ocean Suite</h1>
      <h2>Room Amenities</h2>
      <h3>Private Balcony</h3>
      <p>Starting at $299.00 per night. Rated 4.8/5 stars (142 reviews).</p>
      <p>Hours: Mon-Fri 8:00 AM - 10:00 PM</p>
      <address>120 Harbor Blvd, Miami, FL 33131</address>
      <a href="tel:+13055550199">(305) 555-0199</a>
      <a href="mailto:stay@coastline.example">stay@coastline.example</a>
      <a href="https://instagram.com/coastlinehotel">Instagram</a>
      <img src="/uploads/ocean-suite.jpg" alt="Ocean Suite - Bay View" />
      <details>
        <summary>Is early check-in available?</summary>
        <p>Yes, early check-in is available upon request starting at 12:00 PM.</p>
      </details>
      <dl>
        <dt>Do you allow pets?</dt>
        <dd>Small dogs under 25 lbs are welcome with a one-time cleaning fee.</dd>
      </dl>
    </body>
    </html>"""

    page = extract_page_data(
        html,
        "https://coastline.example/rooms/ocean-suite/?utm_medium=cpc",
        "https://coastline.example/",
        depth=1,
    )
    assert isinstance(page, PageData)
    assert page.title == "Deluxe Ocean Suite - Coastline Hotel"
    assert page.meta_description.startswith("Spacious suite")
    assert page.canonical_url == "https://coastline.example/rooms/ocean-suite/"
    assert page.headings["h1"] == ["Deluxe Ocean Suite"]
    assert page.headings["h2"] == ["Room Amenities"]
    assert page.headings["h3"] == ["Private Balcony"]
    assert [b.name for b in page.breadcrumbs] == ["Home", "Rooms", "Ocean Suite"]
    assert page.nap.name == "Coastline Hotel"
    assert "305" in page.nap.phone
    assert page.nap.email == "stay@coastline.example"
    assert "120 Harbor Blvd" in page.nap.address
    assert "https://instagram.com/coastlinehotel" in page.social_links
    assert len(page.faqs) == 2
    assert any(p.amount == 299.0 and p.currency == "USD" for p in page.prices)
    assert any(r.rating_value == 4.8 and r.review_count == 142 for r in page.ratings)
    assert any("Mo-Su" in h or "Mon-Fri" in h for h in page.hours)
    assert len(page.images) == 1
    assert len(page.existing_jsonld) == 1  # malformed block skipped safely


def test_crawl_site_robots_sitemap_dedupe_and_error_resilience():
    pages_map = {
        "/robots.txt": (
            200,
            "User-agent: *\nDisallow: /private/\nCrawl-delay: 0\nSitemap: https://testsite.example/sitemap.xml\n",
        ),
        "/sitemap.xml": (
            200,
            """<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
              <url><loc>https://testsite.example/about/</loc></url>
              <url><loc>https://testsite.example/about-alias/</loc></url>
              <url><loc>https://testsite.example/private/secret/</loc></url>
              <url><loc>https://testsite.example/broken/</loc></url>
            </urlset>""",
        ),
        "/": (
            200,
            """<html><head><title>Test Site</title><link rel="canonical" href="https://testsite.example/" /></head>
            <body><h1>Welcome to Test Site</h1><p>Explore our curated coastal experiences and suites.</p>
            <a href="/contact/">Contact</a><a href="/brochure.pdf">PDF</a></body></html>""",
        ),
        "/about/": (
            200,
            """<html><head><title>About Us - Test Site</title><link rel="canonical" href="https://testsite.example/about/" /></head>
            <body><h1>About Us</h1><p>Learn about our history and values along the waterfront.</p></body></html>""",
        ),
        "/about-alias/": (
            200,
            """<html><head><title>About Us Alias</title><link rel="canonical" href="https://testsite.example/about/" /></head>
            <body><h1>About Us</h1><p>Duplicate canonical page should be deduped.</p></body></html>""",
        ),
        "/contact/": (
            200,
            """<html><head><title>Contact - Test Site</title></head>
            <body><h1>Contact Us</h1><p>Reach us anytime at (504) 555-0144.</p></body></html>""",
        ),
        "/private/secret/": (200, "<html><body><h1>Secret</h1></body></html>"),
        "/broken/": (500, "Internal Server Error"),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path or "/"
        status, body = pages_map.get(path, (404, "Not Found"))
        return httpx.Response(status_code=status, text=body, request=request)

    transport = httpx.MockTransport(handler)
    report = asyncio.run(
        crawl_site_detailed(
            ["https://testsite.example/"],
            max_pages=10,
            max_depth=2,
            concurrency=2,
            delay_s=0.0,
            respect_robots=True,
            transport=transport,
        )
    )

    urls = [p.canonical_url for p in report.pages]
    assert "https://testsite.example/" in urls
    assert "https://testsite.example/about/" in urls
    assert "https://testsite.example/contact/" in urls
    # Canonical duplicate was deduped (only 1 /about/)
    assert urls.count("https://testsite.example/about/") == 1
    # robots.txt disallow honored
    assert all("/private/" not in u for u in urls)
    assert any("/private/secret/" in u for u in report.skipped_robots)
    # 500 error recorded without crashing
    assert any("/broken/" in e.url and "500" in e.error for e in report.errors)
    # Assets never queued
    assert all("brochure.pdf" not in u for u in report.discovered_urls)


def test_playwright_fallback_invoked_for_spa_shell(monkeypatch):
    spa_shell = '<html><head><title>SPA</title></head><body><div id="root"></div><noscript>Enable JavaScript</noscript></body></html>'
    rendered = '<html><head><title>Rendered SPA Store</title></head><body><h1>Rendered Product</h1><p>Price $49.00 in stock now.</p></body></html>'

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="", request=request)
        if request.url.path.endswith(".xml"):
            return httpx.Response(404, text="", request=request)
        return httpx.Response(200, text=spa_shell, request=request)

    async def fake_pw(url: str, timeout_s: float, user_agent: str):
        return rendered, url, 200

    monkeypatch.setattr("engine.crawler._fetch_with_playwright", fake_pw)
    report = asyncio.run(
        crawl_site_detailed(
            ["https://spa.example/"],
            max_pages=2,
            delay_s=0.0,
            use_playwright_fallback=True,
            transport=httpx.MockTransport(handler),
        )
    )
    assert len(report.pages) == 1
    assert report.pages[0].fetch_method == "playwright"
    assert report.pages[0].h1 == "Rendered Product"
    assert any(p.amount == 49.0 for p in report.pages[0].prices)

    # Also verify backward-compatible crawl_site tuple wrapper signature works
    assert callable(crawl_site)
