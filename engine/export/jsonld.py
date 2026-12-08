"""JSON-LD per-page, site bundle, and ready-to-paste <script> exporters."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Union

from ..builders import build_site_entity_graph
from ..models import PageSchemaResult, SiteAnalysisResult


def _safe_slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "page").lower()).strip("-")
    return s or "page"


def render_paste_snippet(page: PageSchemaResult) -> str:
    """Return a ready-to-paste <script type='application/ld+json'> HTML block."""
    pretty = json.dumps(page.schema_obj, indent=2, ensure_ascii=False)
    return f'<script type="application/ld+json">\n{pretty}\n</script>'


def export_json_bundle(analysis: SiteAnalysisResult, out_dir: Union[str, Path]) -> Dict[str, Any]:
    """Export per-page .jsonld files, .html script snippets, and site-bundle.json into out_dir."""
    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    pages_dir = dest / "pages"
    snippets_dir = dest / "snippets"
    pages_dir.mkdir(exist_ok=True)
    snippets_dir.mkdir(exist_ok=True)

    written_pages: List[str] = []
    written_snippets: List[str] = []
    seen_slugs: set[str] = set()

    for idx, page in enumerate(analysis.pages, start=1):
        slug = _safe_slug(page.tab_title)
        if slug in seen_slugs:
            slug = f"{slug}-{idx}"
        seen_slugs.add(slug)

        json_path = pages_dir / f"{slug}.jsonld"
        json_path.write_text(json.dumps(page.schema_obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written_pages.append(str(json_path))

        snip_path = snippets_dir / f"{slug}.html"
        snip_path.write_text(render_paste_snippet(page) + "\n", encoding="utf-8")
        written_snippets.append(str(snip_path))

    site_graph = build_site_entity_graph(analysis.profile, [p.schema_obj for p in analysis.pages])
    bundle_path = dest / "site-bundle.json"
    bundle_payload = {
        "site_name": analysis.profile.site_name,
        "base_url": analysis.profile.base_url,
        "average_score": analysis.average_score,
        "site_entity_graph": site_graph,
        "pages": [
            {
                "canonical_url": p.canonical_url,
                "page_type": p.page_type,
                "canonical_type": p.canonical_type,
                "confidence": p.confidence,
                "score": p.score,
                "needs_input": [m.model_dump() for m in p.needs_input],
                "schema": p.schema_obj,
            }
            for p in analysis.pages
        ],
    }
    bundle_path.write_text(json.dumps(bundle_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "out_dir": str(dest),
        "site_bundle": str(bundle_path),
        "page_files": written_pages,
        "snippet_files": written_snippets,
    }
