"""SchemaCraft AI — FastAPI visual studio, background job runner, & CLI for automated Schema.org @graph."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine.classifier import CANONICAL_PAGE_TYPES, canonical_to_tab_title
from engine.crawler import crawl_site_detailed
from engine.enrich import apply_enrichment, enrich_page_content
from engine.export import (
    export_before_after_pptx,
    export_csv_audit,
    export_json_bundle,
    export_to_google_doc,
    export_to_google_slides,
    get_gdocs_status,
    get_gslides_status,
    render_before_after_ppt_html,
    render_csv_audit,
    render_markdown_deck,
    render_multitab_html,
    resolve_gdocs_bin,
    resolve_gslides_bin,
)
from engine.generator import build_site_entity_graph, generate_page_schema
from engine.models import (
    ClassificationResult,
    CrawlConfig,
    PageData,
    PageSchemaResult,
    PriceItem,
    SiteAnalysisResult,
    SiteProfile,
)
from engine.validator import extract_graph_topology, validate_schema, validate_site_report
from engine.vocab import (
    GOOGLE_RICH_RESULTS_SPEC,
    GOOGLE_RRT_URL,
    GOOGLE_SEARCH_GALLERY_URL,
    HOTEL_HIERARCHY,
    HOTEL_PROPERTY_SPEC,
    HOTEL_TRAINING_EXAMPLES,
    RICH_RESULTS_TRAINING_EXAMPLES,
    SCHEMA_ORG_RELEASE_DATE,
    SCHEMA_ORG_URL,
    SCHEMA_ORG_VERSION,
    audit_rich_results_eligibility,
    export_full_training_jsonl,
    get_schema_master_system_prompt,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

# Load a local .env when python-dotenv happens to be installed. It stays an
# optional convenience: the CLI and every deterministic code path keep working
# with plain environment variables and no extra dependency.
try:  # pragma: no cover - import-time convenience, covered by the CLI check
    from dotenv import load_dotenv as _load_dotenv

    _load_dotenv(BASE_DIR / ".env")
except ImportError:  # pragma: no cover
    pass

app = FastAPI(
    title="SchemaCraft AI",
    description="Automated website crawler, 13-type classifier, Schema.org @graph generator, validator, and multi-tab Google Doc / CSV / JSON-LD exporter.",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# In-memory background crawl job registry (bounded to latest 40 jobs)
JOBS: Dict[str, Dict[str, Any]] = {}
LATEST_JOB_ID: Optional[str] = None


class AnalyzeRequest(BaseModel):
    urls_text: str = Field(..., min_length=3, description="Root website URL or newline-separated list of page URLs")
    entity_type: str = Field(default="auto", description="auto | Hotel | Restaurant | LocalBusiness")
    max_pages: int = Field(default=8, ge=1, le=50)
    max_depth: int = Field(default=3, ge=0, le=8)
    concurrency: int = Field(default=4, ge=1, le=16)
    delay_s: float = Field(default=0.05, ge=0.0, le=10.0)
    timeout_s: float = Field(default=15.0, ge=1.0, le=60.0)
    respect_robots: bool = True
    use_playwright_fallback: bool = False
    enrich: bool = False


class ExportGDocsRequest(BaseModel):
    analysis: SiteAnalysisResult
    doc_title: Optional[str] = None
    doc_url: Optional[str] = None
    doc_tabs: Optional[List[Dict[str, str]]] = None
    template_b64: Optional[str] = None


class UnifiedExportRequest(BaseModel):
    analysis: Optional[SiteAnalysisResult] = None
    job_id: Optional[str] = None
    format: str = Field(default="json", description="json | csv | markdown | html | gdocs | pptx | ppt-html | gslides")
    doc_title: Optional[str] = None
    out_dir: Optional[str] = None


class PageOverrideRequest(BaseModel):
    job_id: Optional[str] = None
    canonical_url: str
    canonical_type: Optional[str] = None
    tab_title: Optional[str] = None
    title: Optional[str] = None
    meta_description: Optional[str] = None
    telephone: Optional[str] = None
    price: Optional[float] = None
    currency: str = "USD"
    analysis: Optional[SiteAnalysisResult] = None


class ValidateRequest(BaseModel):
    raw_jsonld: str


def _parse_urls(urls_text: str) -> List[str]:
    return [u.strip() for line in urls_text.splitlines() for u in line.split(",") if u.strip()]


def _build_analysis(
    profile: SiteProfile,
    pages: List[PageData],
    *,
    enrich: bool = False,
) -> SiteAnalysisResult:
    results: List[PageSchemaResult] = []
    for p in pages:
        page_input = p
        enriched_meta: Dict[str, Any] = {}
        if enrich:
            enr = enrich_page_content(p)
            page_input = apply_enrichment(p, enr)
            enriched_meta = enr.model_dump()
        res = generate_page_schema(profile, page_input)
        if enriched_meta:
            res.enriched_fields = enriched_meta
        results.append(res)

    avg_score = round(sum(r.score for r in results) / len(results)) if results else 0
    return SiteAnalysisResult(
        profile=profile,
        pages=results,
        average_score=avg_score,
        total_nodes=sum(len(r.graph_nodes) for r in results),
        total_existing_types=sum(len(r.existing_types) for r in results),
        total_generated_types=sum(len(r.generated_types) for r in results),
    )


def _prune_jobs() -> None:
    while len(JOBS) > 40:
        oldest = next(iter(JOBS))
        JOBS.pop(oldest, None)


def _resolve_analysis_from_req(req: UnifiedExportRequest) -> SiteAnalysisResult:
    if req.analysis is not None:
        return req.analysis
    jid = req.job_id or LATEST_JOB_ID
    if jid and jid in JOBS and JOBS[jid].get("analysis_obj") is not None:
        return JOBS[jid]["analysis_obj"]
    raise HTTPException(status_code=400, detail="Provide 'analysis' payload or a completed 'job_id'.")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "landing.html"))


@app.get("/studio")
async def studio() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    gdocs = get_gdocs_status()
    gslides = get_gslides_status()
    return {
        "status": "ok",
        "version": "2.0.0",
        "schema_org_version": SCHEMA_ORG_VERSION,
        "gdocs_available": gdocs["available"],
        "gdocs_authenticated": gdocs["authenticated"],
        "gdocs_status": gdocs["status_text"],
        "gslides_available": gslides["available"],
        "gslides_authenticated": gslides["authenticated"],
        "gslides_status": gslides["status_text"],
    }


@app.get("/api/vocab/hotel")
async def api_vocab_hotel() -> Dict[str, Any]:
    """Return the trained Schema.org V30.1 Hotel property spec and few-shot training examples."""
    return {
        "schema_org_version": SCHEMA_ORG_VERSION,
        "release_date": SCHEMA_ORG_RELEASE_DATE,
        "hierarchy": [list(path) for path in HOTEL_HIERARCHY],
        "property_count": len(HOTEL_PROPERTY_SPEC),
        "properties": HOTEL_PROPERTY_SPEC,
        "training_examples": HOTEL_TRAINING_EXAMPLES,
    }


@app.get("/api/vocab/rich-results")
async def api_vocab_rich_results() -> Dict[str, Any]:
    """Return trained Schema.org V30.1 + Google Search Central & Rich Results Test specifications."""
    combined_examples = [*RICH_RESULTS_TRAINING_EXAMPLES, *HOTEL_TRAINING_EXAMPLES]
    return {
        "schema_org_version": SCHEMA_ORG_VERSION,
        "release_date": SCHEMA_ORG_RELEASE_DATE,
        "sources": {
            "schema_org": SCHEMA_ORG_URL,
            "search_gallery": GOOGLE_SEARCH_GALLERY_URL,
            "rich_results_test": GOOGLE_RRT_URL,
        },
        "feature_count": len(GOOGLE_RICH_RESULTS_SPEC),
        "features": GOOGLE_RICH_RESULTS_SPEC,
        "training_example_count": len(combined_examples),
        "training_examples": combined_examples,
        "system_prompt": get_schema_master_system_prompt(),
    }


@app.get("/api/vocab/training.jsonl")
async def api_vocab_training_jsonl() -> PlainTextResponse:
    """Download the complete Schema.org V30.1 + Google Rich Results SFT training corpus in JSONL format."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = export_full_training_jsonl(Path(tmpdir) / "schemacraft_training.jsonl")
        content = out_path.read_text(encoding="utf-8")
    return PlainTextResponse(content, media_type="application/x-ndjson")


@app.post("/api/analyze", response_model=SiteAnalysisResult)
async def analyze(req: AnalyzeRequest) -> SiteAnalysisResult:
    raw_urls = _parse_urls(req.urls_text)
    if not raw_urls:
        raise HTTPException(status_code=400, detail="Please enter at least one valid website or page URL.")

    cfg = CrawlConfig(
        max_pages=req.max_pages,
        max_depth=req.max_depth,
        concurrency=req.concurrency,
        delay_s=req.delay_s,
        timeout_s=req.timeout_s,
        respect_robots=req.respect_robots,
        use_playwright_fallback=req.use_playwright_fallback,
    )
    report = await crawl_site_detailed(raw_urls, config=cfg)
    if not report.pages:
        raise HTTPException(status_code=422, detail="Could not fetch any readable HTML pages from the provided URL(s).")

    if req.entity_type != "auto":
        report.profile.entity_type = req.entity_type

    return _build_analysis(report.profile, report.pages, enrich=req.enrich)


async def _run_background_crawl(job_id: str, req: AnalyzeRequest) -> None:
    job = JOBS[job_id]
    job["status"] = "running"
    job["progress_pct"] = 15
    job["logs"].append("Discovering robots.txt & sitemaps...")

    try:
        raw_urls = _parse_urls(req.urls_text)
        cfg = CrawlConfig(
            max_pages=req.max_pages,
            max_depth=req.max_depth,
            concurrency=req.concurrency,
            delay_s=req.delay_s,
            timeout_s=req.timeout_s,
            respect_robots=req.respect_robots,
            use_playwright_fallback=req.use_playwright_fallback,
        )
        report = await crawl_site_detailed(raw_urls, config=cfg)
        job["discovered"] = len(report.discovered_urls)
        job["crawled"] = len(report.pages)
        job["progress_pct"] = 65
        job["logs"].append(f"Crawled {len(report.pages)} pages ({len(report.errors)} errors, {len(report.skipped_robots)} robots-skipped)")

        if not report.pages:
            job["status"] = "failed"
            job["error"] = "Could not fetch any readable HTML pages from the provided URL(s)."
            return

        if req.entity_type != "auto":
            report.profile.entity_type = req.entity_type

        analysis = _build_analysis(report.profile, report.pages, enrich=req.enrich)
        site_report = validate_site_report(analysis.pages)
        job["raw_pages"] = {p.canonical_url: p for p in report.pages}
        job["analysis_obj"] = analysis
        job["analysis"] = analysis.model_dump()
        job["site_report"] = site_report
        job["progress_pct"] = 100
        job["status"] = "completed"
        job["logs"].append(f"Completed @graph synthesis (avg score {analysis.average_score}/100)")
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = str(exc)
        job["logs"].append(f"Job failed: {exc}")


@app.post("/api/crawl")
async def api_start_crawl(req: AnalyzeRequest) -> Dict[str, Any]:
    raw_urls = _parse_urls(req.urls_text)
    if not raw_urls:
        raise HTTPException(status_code=400, detail="Please enter at least one valid website or page URL.")
    global LATEST_JOB_ID
    job_id = uuid.uuid4().hex[:12]
    JOBS[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "progress_pct": 0,
        "discovered": 0,
        "crawled": 0,
        "current_url": raw_urls[0],
        "logs": [f"Queued crawl for {raw_urls[0]}"],
        "analysis": None,
        "analysis_obj": None,
        "site_report": None,
        "raw_pages": {},
        "error": None,
    }
    LATEST_JOB_ID = job_id
    _prune_jobs()
    asyncio.create_task(_run_background_crawl(job_id, req))
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/jobs/{job_id}")
async def api_get_job(job_id: str) -> Dict[str, Any]:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "progress_pct": job["progress_pct"],
        "discovered": job["discovered"],
        "crawled": job["crawled"],
        "current_url": job["current_url"],
        "logs": job["logs"],
        "analysis": job["analysis"],
        "site_report": job["site_report"],
        "error": job["error"],
    }


@app.get("/api/jobs/{job_id}/stream")
async def api_stream_job(job_id: str) -> StreamingResponse:
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")

    async def event_gen() -> AsyncGenerator[str, None]:
        last_payload = ""
        for _ in range(120):
            job = JOBS.get(job_id)
            if not job:
                break
            snapshot = {
                "job_id": job["job_id"],
                "status": job["status"],
                "progress_pct": job["progress_pct"],
                "discovered": job["discovered"],
                "crawled": job["crawled"],
                "logs": job["logs"][-5:],
                "error": job["error"],
            }
            encoded = json.dumps(snapshot)
            if encoded != last_payload:
                yield f"data: {encoded}\n\n"
                last_payload = encoded
            if job["status"] in ("completed", "failed"):
                break
            await asyncio.sleep(0.25)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/api/pages")
async def api_get_pages(job_id: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    jid = job_id or LATEST_JOB_ID
    if not jid or jid not in JOBS:
        return {"job_id": None, "pages": [], "site_report": None}
    job = JOBS[jid]
    analysis: Optional[SiteAnalysisResult] = job.get("analysis_obj")
    if analysis is None:
        return {"job_id": jid, "status": job["status"], "pages": [], "site_report": None}
    return {
        "job_id": jid,
        "status": job["status"],
        "average_score": analysis.average_score,
        "site_report": job.get("site_report"),
        "pages": [
            {
                "canonical_url": p.canonical_url,
                "tab_title": p.tab_title,
                "page_type": p.page_type,
                "canonical_type": p.canonical_type,
                "confidence": p.confidence,
                "score": p.score,
                "needs_input": [m.model_dump() for m in p.needs_input],
                "existing_types": p.existing_types,
                "generated_types": p.generated_types,
                "classification_reasons": p.classification_reasons,
            }
            for p in analysis.pages
        ],
    }


@app.post("/api/pages/override")
async def api_override_page(req: PageOverrideRequest) -> Dict[str, Any]:
    analysis: Optional[SiteAnalysisResult] = req.analysis
    job = JOBS.get(req.job_id or LATEST_JOB_ID or "")
    if analysis is None and job is not None:
        analysis = job.get("analysis_obj")
    if analysis is None:
        raise HTTPException(status_code=400, detail="No active analysis or job_id available to override.")

    target_idx = next(
        (i for i, p in enumerate(analysis.pages) if p.canonical_url.rstrip("/") == req.canonical_url.rstrip("/")),
        -1,
    )
    if target_idx < 0:
        raise HTTPException(status_code=404, detail=f"Page not found in analysis: {req.canonical_url}")

    cur_res = analysis.pages[target_idx]
    raw_page = (job or {}).get("raw_pages", {}).get(cur_res.canonical_url)
    page_data = raw_page.model_copy(deep=True) if raw_page is not None else PageData(
        requested_url=cur_res.canonical_url,
        canonical_url=cur_res.canonical_url,
        redirected_from=cur_res.redirected_from,
        page_type=cur_res.page_type,
        tab_title=cur_res.tab_title,
        title=cur_res.title,
        meta_description=cur_res.meta_description,
        existing_jsonld=cur_res.existing_jsonld,
    )

    if req.title is not None:
        page_data.title = req.title
        page_data.h1 = req.title
    if req.meta_description is not None:
        page_data.meta_description = req.meta_description
    if req.telephone is not None:
        page_data.nap.phone = req.telephone
        analysis.profile.telephone = req.telephone
    if req.price is not None:
        page_data.prices = [PriceItem(amount=req.price, currency=req.currency, raw_text=f"{req.currency} {req.price}")]

    override_ctype = req.canonical_type if req.canonical_type in CANONICAL_PAGE_TYPES else (cur_res.canonical_type or "Service")
    new_tab = req.tab_title or (canonical_to_tab_title(override_ctype) if req.canonical_type else cur_res.tab_title)
    page_data.tab_title = new_tab
    if req.canonical_type:
        page_data.page_type = req.canonical_type.lower()

    cls = ClassificationResult(
        page_type=page_data.page_type,
        canonical_type=override_ctype,
        tab_title=new_tab,
        confidence=1.0,
        reasons=["Manual override in SchemaCraft Studio"],
        method="override",
    )
    updated_page = generate_page_schema(analysis.profile, page_data, classification=cls)
    analysis.pages[target_idx] = updated_page
    analysis.average_score = round(sum(p.score for p in analysis.pages) / len(analysis.pages))
    analysis.total_nodes = sum(len(p.graph_nodes) for p in analysis.pages)
    analysis.total_generated_types = sum(len(p.generated_types) for p in analysis.pages)

    if job is not None:
        job["analysis_obj"] = analysis
        job["analysis"] = analysis.model_dump()
        job["site_report"] = validate_site_report(analysis.pages)

    return {"page": updated_page.model_dump(), "analysis": analysis.model_dump()}


@app.post("/api/export")
async def api_unified_export(req: UnifiedExportRequest) -> Any:
    analysis = _resolve_analysis_from_req(req)
    fmt = req.format.lower().strip()
    if fmt == "csv":
        return PlainTextResponse(render_csv_audit(analysis), media_type="text/csv")
    if fmt == "markdown":
        return PlainTextResponse(render_markdown_deck(analysis), media_type="text/markdown")
    if fmt == "html":
        return HTMLResponse(render_multitab_html(analysis, req.doc_title or ""), media_type="text/html")
    if fmt == "json":
        if req.out_dir:
            return JSONResponse(export_json_bundle(analysis, req.out_dir))
        return JSONResponse({
            "site_entity_graph": build_site_entity_graph(analysis.profile, [p.schema_obj for p in analysis.pages]),
            "pages": [p.model_dump() for p in analysis.pages],
        })
    if fmt == "gdocs":
        return await api_export_gdocs(ExportGDocsRequest(analysis=analysis, doc_title=req.doc_title))
    if fmt == "pptx":
        return await api_export_pptx(ExportGDocsRequest(analysis=analysis, doc_title=req.doc_title))
    if fmt == "ppt-html":
        return await api_export_ppt_html(ExportGDocsRequest(analysis=analysis, doc_title=req.doc_title))
    if fmt == "gslides":
        return await api_export_gslides(ExportGDocsRequest(analysis=analysis, doc_title=req.doc_title))
    raise HTTPException(status_code=400, detail=f"Unsupported export format: {req.format}")


@app.post("/api/export/gdocs")
async def api_export_gdocs(req: ExportGDocsRequest) -> Dict[str, Any]:
    if not resolve_gdocs_bin():
        raise HTTPException(status_code=501, detail="gdocs CLI is not installed on this host.")
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(
            None,
            export_to_google_doc,
            req.analysis,
            req.doc_title or "",
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Google Docs export failed: {exc}")


async def _start_cli_oauth_login(bin_path: Optional[str], cli_name: str, status: Dict[str, Any]) -> Dict[str, Any]:
    if not bin_path:
        raise HTTPException(status_code=501, detail=f"{cli_name} CLI is not installed on this host.")
    if status.get("authenticated"):
        return {"authenticated": True, "url": None, "message": status.get("status_text", "")}
    try:
        proc = subprocess.Popen(
            [bin_path, "auth", "login"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        url: Optional[str] = None
        lines: List[str] = []
        if proc.stdout is not None:
            loop = asyncio.get_running_loop()

            def _read_login_banner() -> None:
                nonlocal url
                assert proc.stdout is not None
                for _ in range(12):
                    line = proc.stdout.readline()
                    if not line:
                        break
                    lines.append(line.strip())
                    m = re.search(r"https://\S+", line)
                    if m:
                        url = m.group(0).rstrip(".,)")
                        break

            try:
                await asyncio.wait_for(loop.run_in_executor(None, _read_login_banner), timeout=3.0)
            except asyncio.TimeoutError:
                pass
        return {
            "authenticated": False,
            "url": url,
            "message": "\n".join(lines) or f"Started {cli_name} auth login; complete OAuth in your browser.",
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to start {cli_name} auth login: {exc}")


@app.post("/api/gdocs/login")
async def api_gdocs_login() -> Dict[str, Any]:
    return await _start_cli_oauth_login(resolve_gdocs_bin(), "gdocs", get_gdocs_status())


@app.post("/api/gslides/login")
async def api_gslides_login() -> Dict[str, Any]:
    return await _start_cli_oauth_login(resolve_gslides_bin(), "gslides", get_gslides_status())


@app.post("/api/export/gslides")
async def api_export_gslides(req: ExportGDocsRequest) -> Dict[str, Any]:
    if not resolve_gslides_bin():
        raise HTTPException(status_code=501, detail="gslides CLI is not installed on this host.")
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(
            None,
            lambda: export_to_google_slides(
                req.analysis,
                req.doc_title or "",
                doc_url=req.doc_url or "",
                doc_tabs=req.doc_tabs,
            ),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Google Slides export failed: {exc}")


@app.post("/api/export/pptx")
async def api_export_pptx(req: ExportGDocsRequest) -> Response:
    import base64
    import tempfile

    slug = re.sub(r"[^a-z0-9-]+", "-", (req.analysis.profile.site_name or "schema").lower()).strip("-") or "schema"
    with tempfile.TemporaryDirectory() as tmpdir:
        tpl_path = None
        if req.template_b64:
            tpl_path = Path(tmpdir) / "uploaded_template.pptx"
            tpl_path.write_bytes(base64.b64decode(req.template_b64))
        out_file = export_before_after_pptx(
            req.analysis,
            Path(tmpdir) / f"{slug}-before-after.pptx",
            doc_url=req.doc_url or "",
            doc_tabs=req.doc_tabs,
            template_path=tpl_path,
        )
        data = out_file.read_bytes()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{slug}-schema-optimization.pptx"'},
    )


@app.post("/api/export/ppt-html")
async def api_export_ppt_html(req: ExportGDocsRequest) -> HTMLResponse:
    html_ppt = render_before_after_ppt_html(
        req.analysis,
        req.doc_title or "",
        doc_url=req.doc_url or "",
        doc_tabs=req.doc_tabs,
    )
    return HTMLResponse(html_ppt, media_type="text/html")


@app.post("/api/export/markdown")
async def api_export_markdown(req: ExportGDocsRequest) -> PlainTextResponse:
    md = render_markdown_deck(req.analysis)
    return PlainTextResponse(md, media_type="text/markdown")


@app.post("/api/export/html")
async def api_export_html(req: ExportGDocsRequest) -> HTMLResponse:
    html_doc = render_multitab_html(req.analysis, req.doc_title or "")
    return HTMLResponse(html_doc, media_type="text/html")


@app.post("/api/validate")
async def api_validate(req: ValidateRequest) -> Dict[str, Any]:
    raw = req.raw_jsonld.strip()
    raw = raw.replace('<script type="application/ld+json">', "").replace("</script>", "").strip()
    try:
        parsed = json.loads(raw)
    except Exception as exc:
        return {
            "valid": False,
            "score": 0,
            "checks": [{"name": "JSON Syntax", "passed": False, "severity": "error", "message": str(exc)}],
            "graph_nodes": [],
            "graph_edges": [],
        }
    score, checks = validate_schema(parsed)
    nodes, edges = extract_graph_topology(parsed)
    rrt = audit_rich_results_eligibility(parsed)
    return {
        "valid": True,
        "score": score,
        "checks": [c.model_dump() for c in checks],
        "rich_results": rrt,
        "graph_nodes": nodes,
        "graph_edges": edges,
    }


async def _run_cli(
    urls: List[str],
    max_pages: int,
    do_gdocs: bool,
    do_gslides: bool,
    out_md: str,
    out_json: str,
    out_csv: str,
    out_pptx: str,
    enrich: bool,
) -> None:
    report = await crawl_site_detailed(urls, max_pages=max_pages)
    analysis = _build_analysis(report.profile, report.pages, enrich=enrich)
    print(f"Analyzed {report.profile.site_name} ({len(analysis.pages)} pages, avg score {analysis.average_score}/100)")
    if out_json:
        manifest = export_json_bundle(analysis, out_json)
        print(f"Saved JSON-LD bundle -> {manifest['site_bundle']} ({len(manifest['page_files'])} pages)")
    if out_md:
        Path(out_md).write_text(render_markdown_deck(analysis), encoding="utf-8")
        print(f"Saved Markdown deck -> {out_md}")
    if out_csv:
        written_csv = export_csv_audit(analysis, out_csv)
        print(f"Saved CSV audit -> {written_csv}")
    doc_url = ""
    doc_tabs = None
    if do_gdocs:
        res = export_to_google_doc(analysis)
        doc_url = res.get("url", "")
        doc_tabs = res.get("tabs")
        print(f"Created Google Doc: {doc_url}")
    if out_pptx:
        pptx_path = export_before_after_pptx(analysis, out_pptx, doc_url=doc_url, doc_tabs=doc_tabs)
        print(f"Saved Before/After PPTX -> {pptx_path}")
    if do_gslides:
        sres = export_to_google_slides(analysis, doc_url=doc_url, doc_tabs=doc_tabs)
        print(f"Created Google Slides deck: {sres['url']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SchemaCraft AI Visual Studio & CLI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--cli", nargs="+", help="Run headless CLI analysis on one or more URLs")
    parser.add_argument("--max-pages", type=int, default=8)
    parser.add_argument("--export-docs", "--export-gdocs", dest="export_docs", action="store_true")
    parser.add_argument("--export-slides", "--export-gslides", dest="export_slides", action="store_true")
    parser.add_argument("--out-json", default="", help="Output directory for JSON-LD per-page + site bundle")
    parser.add_argument("--out-md", default="", help="Output path for Markdown report")
    parser.add_argument("--out-csv", default="", help="Output path for CSV audit")
    parser.add_argument("--out-pptx", default="", help="Output path for Before/After PPTX deck")
    parser.add_argument("--enrich", action="store_true", help="Enable provider-agnostic AI enrichment")
    args = parser.parse_args()

    if args.cli:
        asyncio.run(
            _run_cli(
                args.cli,
                args.max_pages,
                args.export_docs,
                args.export_slides,
                args.out_md,
                args.out_json,
                args.out_csv,
                args.out_pptx,
                args.enrich,
            )
        )
    else:
        uvicorn.run(app, host=args.host, port=args.port)
