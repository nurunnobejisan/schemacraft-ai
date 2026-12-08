# SchemaCraft AI — Visual Schema.org `@graph` Studio & Google Docs Generator

**SchemaCraft AI** is an automated Schema.org structured-data studio and multi-tab Google Docs generator built for hospitality, dining, and local business websites.

Paste a root website URL (auto-discovers pages via sitemap and navigation) or specific page URLs, and SchemaCraft AI will:

1. **Crawl & Extract Structured Entities** — Resolves canonical URLs & 301 redirects, harvests existing JSON-LD, OpenGraph metadata, NAP & GeoCoordinates, FAQs (including accordion DOM and `FAQPage` JSON-LD), rooms/suites, offers, local attractions, gallery photography, and WordPress/Elementor AJAX event venues.
2. **Generate Linked Schema.org `@graph` JSON-LD** — Produces clean, Google Rich Results-ready `<script type="application/ld+json">` blocks with interconnected `@id` references (`WebSite`, `Hotel`/`Restaurant`, `WebPage`/`CollectionPage`, `BreadcrumbList`, `FAQPage`, `EventVenue`, `ImageGallery`, `TouristAttraction`, `Offer`, `HotelRoom`/`Suite`).
3. **Visualize & Audit** — Interactive SVG Knowledge Graph explorer, Entity Property Inspector, Simulated Google Rich Snippet preview, Before-vs-After Schema Coverage diff, and 6-point JSON-LD validation.
4. **1-Click Export** — Export directly to a formatted **multi-tab Google Doc** (via `gdocs` CLI, with a `Definition` tab + one tab per page), a **Markdown Deck**, or a **JSON Bundle**.

## Quickstart

```bash
pip install -r requirements.txt
python3 app.py --host 127.0.0.1 --port 8090
```

Open `http://127.0.0.1:8090/` for the **Animated Product Showcase** or `http://127.0.0.1:8090/studio` for the **Interactive Knowledge Graph Studio**.

### Headless CLI Mode

```bash
# Generate a Markdown Schema Optimization deck
python3 app.py --cli https://maisonmetier.com/ --max-pages 8 --out-md maison-metier-schema.md

# Crawl specific pages and export directly to a multi-tab Google Doc
python3 app.py --cli \
  https://maisonmetier.com/amenities-experiences/ \
  https://maisonmetier.com/explore/ \
  https://maisonmetier.com/private-events/ \
  https://maisonmetier.com/gallery/ \
  --export-gdocs
```

## Project Structure

```
schema-studio/
├── app.py                  # FastAPI server + REST API + CLI entry point
├── engine/
│   ├── models.py           # Pydantic data models
│   ├── classifier.py       # URL & page-type classifier
│   ├── crawler.py          # Async sitemap/nav crawler & content/AJAX extractor
│   ├── generator.py        # Schema.org @graph JSON-LD builder
│   ├── validator.py        # JSON-LD validator, scorer & graph topology builder
│   └── exporter.py         # Markdown & multi-tab Google Docs exporter
├── static/
│   ├── index.html          # Visual studio SPA
│   ├── styles.css          # Dark-glass UI styling
│   └── app.js              # Interactive SVG Knowledge Graph & API client
└── tests/
    └── test_engine.py      # Unit tests for classification, generation & validation
```

## Running Tests

```bash
pytest -v
```
