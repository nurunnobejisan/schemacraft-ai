# SchemaCraft AI — Automated Website Crawler, Schema.org `@graph` Builder & Multi-Tab Google Docs Studio

**Live App:** [https://schemacraft-ai-theta.vercel.app](https://schemacraft-ai-theta.vercel.app)

**SchemaCraft AI** (`v2.0.0`) is an end-to-end Schema.org structured-data engineering platform and animated visual studio. Given a website URL, it politely crawls the site, classifies pages across 13 Schema.org types, builds grounded `@graph` JSON-LD without fabricating missing fields, validates `@id` integrity and visible-content alignment, and exports ready-to-paste JSON-LD, CSV audits, Markdown/HTML decks, and multi-tab Google Docs.

---

## Architecture

```text
app.py                          FastAPI server, background crawl jobs (/api/crawl, SSE), CLI
engine/
├── models.py                   Typed Pydantic models (PageData, CrawlReport, ClassificationResult, MissingField, PageSchemaResult)
├── crawler.py                  Master crawler: robots.txt, sitemap-first discovery, BFS, canonical dedupe, Playwright fallback
├── classifier.py               Deterministic + optional LLM fallback classifier across 13 canonical page types
├── generator.py                Per-page & site-wide @graph orchestrator
├── enrich.py                   Provider-agnostic AI enrichment (env-var configured, SHA-256 cached, strictly grounded)
├── validator.py                JSON syntax, required fields, @id integrity, duplicate singletons, canonical & visible-text checks
├── builders/
│   ├── __init__.py             BUILDER_REGISTRY, build_page_graph, build_site_entity_graph
│   ├── site.py                 Shared Organization, WebSite, LocalBusiness/Hotel entities with stable @id
│   └── types.py                13 canonical type builders + missing-field tracking (never fabricates data)
└── export/
    ├── jsonld.py               Per-page .jsonld, <script> snippets, and site-bundle.json
    ├── csv_audit.py            Full-site CSV audit report
    ├── markdown.py             Markdown deck & offline Google-Docs-ready Multi-Tab HTML pack
    └── gdocs.py                Multi-tab Google Docs publisher via gdocs CLI + OAuth setup guide
static/
├── tokens.css                  SEO-Studio inspired Midnight Obsidian + Cyber-Lime / Sky-Cyan tokens (Light & Dark)
├── components.css / styles.css 4-zone animated IDE, ER canvas, Pages & Audit override table, Export modal
├── landing.html / landing.js   Animated landing page with neural constellation canvas & looping GIF telemetry
└── assets/                     Light & dark animated GIF telemetry loops (radar-sweep, neural-graph, laser-crawl, packet-telemetry)
```

---

## Supported Page Types (13 Canonical Types)

`Home` · `About` · `Service` · `Product` (`Offer` + `AggregateRating`) · `Article` · `FAQ` (`FAQPage`) · `Contact` (`ContactPage`) · `Location` (`Place`) · `Hotel` · `Room` (`HotelRoom`) · `Event` · `Category` (`CollectionPage` / `ItemList`) · `Person`

> **Strict Grounding Policy:** Builders only emit prices, ratings, reviews, dates, or addresses actually found on the crawled page. Missing required or recommended properties are recorded in `needs_input` rather than fabricated.

---

## Quickstart

```bash
git clone https://github.com/nurunnobejisan/schemacraft-ai.git
cd schemacraft-ai
pip install -r requirements.txt
python3 app.py --host 127.0.0.1 --port 8090
```

- **Landing Showcase:** `http://127.0.0.1:8090/`
- **Interactive Studio IDE:** `http://127.0.0.1:8090/studio`

---

## CLI Usage

```bash
python3 app.py --cli https://maisonmetier.com/ \
  --max-pages 25 \
  --out-json out/ \
  --out-md report.md \
  --out-csv audit.csv \
  --export-docs
```

Optional flags:
- `--max-pages <N>` — cap crawled pages (default `8`)
- `--out-json <dir>` — export per-page `.jsonld`, pasteable `.html` `<script>` snippets, and `site-bundle.json`
- `--out-md <file>` — export Markdown report
- `--out-csv <file>` — export CSV audit (`tab_title`, `canonical_url`, `canonical_type`, `confidence`, `score`, `needs_input_count`, errors/warnings)
- `--export-docs` (or `--export-gdocs`) — publish a live multi-tab Google Doc via `gdocs` CLI
- `--enrich` — run cached content enrichment

---

## API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | `GET` | Server health + `gdocs` CLI availability & OAuth status |
| `/api/analyze` | `POST` | Synchronous crawl + `@graph` synthesis (`SiteAnalysisResult`) |
| `/api/crawl` | `POST` | Launch background crawl job (`{job_id, status}`) |
| `/api/jobs/{id}` | `GET` | Poll job status, progress %, logs, `analysis`, and `site_report` |
| `/api/jobs/{id}/stream` | `GET` | Server-Sent Events (`text/event-stream`) live progress stream |
| `/api/pages` | `GET` | List crawled pages with detected types, confidence, scores, and `needs_input` |
| `/api/pages/override` | `POST` | Override page type or metadata fields and re-score immediately |
| `/api/export` | `POST` | Unified exporter (`format`: `json`, `csv`, `markdown`, `html`, `gdocs`) |
| `/api/export/gdocs` | `POST` | Create a multi-tab Google Doc with Definition + one tab per page |
| `/api/gdocs/login` | `POST` | Trigger `gdocs auth login` and return OAuth URL |
| `/api/validate` | `POST` | Validate raw JSON-LD markup and extract graph topology |

---

## Environment Variables & Limits

Copy `.env.example` to `.env` (gitignored) and fill in what you need — `app.py` loads it automatically when `python-dotenv` is installed, and falls back to plain `export`ed variables otherwise. No variable is required.

| Variable | Purpose | Default |
|---|---|---|
| `SCHEMACRAFT_API_KEY` or `OPENAI_API_KEY` | Optional API key for LLM classification fallback & AI enrichment | Unset (uses deterministic rules + local extractive heuristic) |
| `SCHEMACRAFT_BASE_URL` | OpenAI-compatible chat completions base URL | `https://api.openai.com/v1` |
| `SCHEMACRAFT_MODEL` | Model name for LLM enrichment/classification | `gpt-4o-mini` |

**Polite Crawling & Safety Limits:**
- Always checks `/robots.txt` (`Disallow` and `Crawl-delay`) when `respect_robots=True`.
- Configurable `max_pages` (1–50 API / up to 200 config), `max_depth`, `concurrency`, `delay_s`, and `timeout_s`.
- Strips tracking query parameters (`utm_*`, `fbclid`, `gclid`, etc.), skips static assets, and never scrapes behind authentication walls.

### Google Docs OAuth Setup
1. Install the `gdocs` CLI and ensure it is on `PATH` (or `~/.gemini/antigravity/bin/gdocs`).
2. Run `gdocs auth login` (or click **Sign in to Google Docs** inside the Studio Export dialog) and complete OAuth in your browser.
3. Confirm with `gdocs auth status`, then click **Create Multi-Tab Google Doc** or pass `--export-docs` on the CLI.

---

## Running Tests

```bash
pytest -v
```

## License

MIT. See [LICENSE](LICENSE).
