"""SchemaCraft AI — FastAPI visual studio & CLI for automated Schema.org optimization."""

import argparse
import asyncio
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from engine.crawler import crawl_site
from engine.exporter import export_to_google_doc, render_markdown_deck
from engine.generator import generate_page_schema
from engine.models import SiteAnalysisResult
from engine.validator import extract_graph_topology, validate_schema

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="SchemaCraft AI",
    description="Automated website crawler, Schema.org @graph generator, visual knowledge graph explorer, and multi-tab Google Doc exporter.",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class AnalyzeRequest(BaseModel):
    urls_text: str = Field(..., min_length=3, description="Root website URL or newline-separated list of page URLs")
    entity_type: str = Field(default="auto", description="auto | Hotel | Restaurant | LocalBusiness")
    max_pages: int = Field(default=8, ge=1, le=20)


class ExportGDocsRequest(BaseModel):
    analysis: SiteAnalysisResult
    doc_title: Optional[str] = None


class ValidateRequest(BaseModel):
    raw_jsonld: str


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "landing.html"))


@app.get("/studio")
async def studio() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "gdocs_available": shutil.which("gdocs") is not None,
    }


@app.post("/api/analyze", response_model=SiteAnalysisResult)
async def analyze(req: AnalyzeRequest) -> SiteAnalysisResult:
    raw_urls = [u.strip() for line in req.urls_text.splitlines() for u in line.split(",") if u.strip()]
    if not raw_urls:
        raise HTTPException(status_code=400, detail="Please enter at least one valid website or page URL.")

    profile, pages = await crawl_site(raw_urls, max_pages=req.max_pages)
    if not pages:
        raise HTTPException(status_code=422, detail="Could not fetch any readable HTML pages from the provided URL(s).")

    if req.entity_type != "auto":
        profile.entity_type = req.entity_type

    results = [generate_page_schema(profile, p) for p in pages]
    avg_score = round(sum(r.score for r in results) / len(results)) if results else 0
    total_nodes = sum(len(r.graph_nodes) for r in results)
    total_existing = sum(len(r.existing_types) for r in results)
    total_generated = sum(len(r.generated_types) for r in results)

    return SiteAnalysisResult(
        profile=profile,
        pages=results,
        average_score=avg_score,
        total_nodes=total_nodes,
        total_existing_types=total_existing,
        total_generated_types=total_generated,
    )


@app.post("/api/export/gdocs")
async def api_export_gdocs(req: ExportGDocsRequest) -> Dict[str, Any]:
    if shutil.which("gdocs") is None:
        raise HTTPException(status_code=501, detail="gdocs CLI is not installed on this host.")
    loop = asyncio.get_running_loop()
    try:
        result = await loop.run_in_executor(
            None,
            export_to_google_doc,
            req.analysis,
            req.doc_title or "",
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Google Docs export failed: {exc}")


@app.post("/api/export/markdown")
async def api_export_markdown(req: ExportGDocsRequest) -> PlainTextResponse:
    md = render_markdown_deck(req.analysis)
    return PlainTextResponse(md, media_type="text/markdown")


@app.post("/api/validate")
async def api_validate(req: ValidateRequest) -> Dict[str, Any]:
    raw = req.raw_jsonld.strip()
    raw = raw.replace("<script type=\"application/ld+json\">", "").replace("</script>", "").strip()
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
    return {
        "valid": True,
        "score": score,
        "checks": [c.model_dump() for c in checks],
        "graph_nodes": nodes,
        "graph_edges": edges,
    }


async def _run_cli(urls: List[str], max_pages: int, do_gdocs: bool, out_md: str) -> None:
    profile, pages = await crawl_site(urls, max_pages=max_pages)
    results = [generate_page_schema(profile, p) for p in pages]
    analysis = SiteAnalysisResult(
        profile=profile,
        pages=results,
        average_score=round(sum(r.score for r in results) / len(results)) if results else 0,
        total_nodes=sum(len(r.graph_nodes) for r in results),
        total_existing_types=sum(len(r.existing_types) for r in results),
        total_generated_types=sum(len(r.generated_types) for r in results),
    )
    print(f"Analyzed {profile.site_name} ({len(results)} pages, avg score {analysis.average_score}/100)")
    if out_md:
        Path(out_md).write_text(render_markdown_deck(analysis), encoding="utf-8")
        print(f"Saved Markdown deck -> {out_md}")
    if do_gdocs:
        res = export_to_google_doc(analysis)
        print(f"Created Google Doc: {res['url']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SchemaCraft AI Visual Studio & CLI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--cli", nargs="+", help="Run headless CLI analysis on one or more URLs")
    parser.add_argument("--max-pages", type=int, default=8)
    parser.add_argument("--export-gdocs", action="store_true")
    parser.add_argument("--out-md", default="")
    args = parser.parse_args()

    if args.cli:
        asyncio.run(_run_cli(args.cli, args.max_pages, args.export_gdocs, args.out_md))
    else:
        uvicorn.run(app, host=args.host, port=args.port)
