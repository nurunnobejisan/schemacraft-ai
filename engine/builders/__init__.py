"""Modular Schema.org @graph builder registry."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Set, Tuple

from ..classifier import CANONICAL_TYPE_MAP, classify_page_detailed
from ..models import ClassificationResult, MissingField, PageData, SiteProfile
from .site import build_site_entities
from .types import BUILDER_REGISTRY, build_breadcrumb_node, build_webpage_node


def build_page_graph(
    profile: SiteProfile,
    page: PageData,
    *,
    classification: Optional[ClassificationResult] = None,
) -> Tuple[Dict[str, Any], str, ClassificationResult, List[MissingField]]:
    """Build a complete Schema.org @graph JSON-LD payload and script block for one page."""
    cls = classification or classify_page_detailed(page, profile.base_url)
    canonical_type = cls.canonical_type or CANONICAL_TYPE_MAP.get(page.page_type, "Service")
    builder = BUILDER_REGISTRY.get(canonical_type, BUILDER_REGISTRY["Service"])

    site_nodes, site_missing = build_site_entities(profile)
    page_nodes, page_missing, webpage_type, main_entity_id = builder(profile, page)
    webpage_node, wp_missing = build_webpage_node(profile, page, webpage_type, main_entity_id)
    breadcrumb_node = build_breadcrumb_node(profile, page)

    video_nodes: List[Dict[str, Any]] = []
    for v_idx, vid in enumerate(page.videos[:2], start=1):
        if vid.get("content_url") and vid.get("thumbnail_url") and vid.get("upload_date"):
            video_nodes.append({
                "@type": "VideoObject",
                "@id": f"{page.canonical_url}#video-{v_idx}",
                "name": vid.get("name") or page.h1 or page.title or "Featured Video",
                "description": vid.get("description") or page.meta_description or (page.paragraphs[0] if page.paragraphs else ""),
                "contentUrl": vid["content_url"],
                "thumbnailUrl": [vid["thumbnail_url"]],
                "uploadDate": vid["upload_date"],
            })

    graph: List[Dict[str, Any]] = [*site_nodes, webpage_node, breadcrumb_node, *page_nodes, *video_nodes]

    # Deduplicate by @id while preserving order
    seen_ids: Set[str] = set()
    deduped_graph: List[Dict[str, Any]] = []
    for node in graph:
        nid = node.get("@id")
        if nid and nid in seen_ids:
            continue
        if nid:
            seen_ids.add(str(nid))
        deduped_graph.append(node)

    schema_obj: Dict[str, Any] = {
        "@context": "https://schema.org",
        "@graph": deduped_graph,
    }
    pretty = json.dumps(schema_obj, indent=2, ensure_ascii=False)
    script_html = f'<script type="application/ld+json">\n{pretty}\n</script>'

    # Deduplicate MissingField items
    all_missing: List[MissingField] = []
    seen_m: Set[Tuple[str, str]] = set()
    for m in [*site_missing, *wp_missing, *page_missing]:
        key = (m.schema_type, m.field)
        if key not in seen_m:
            seen_m.add(key)
            all_missing.append(m)

    return schema_obj, script_html, cls, all_missing


def build_site_entity_graph(profile: SiteProfile, page_graphs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Merge per-page @graph nodes into a deduplicated site-wide Schema.org @graph bundle."""
    seen: Set[str] = set()
    merged: List[Dict[str, Any]] = []
    site_nodes, _ = build_site_entities(profile)
    for n in site_nodes:
        nid = str(n.get("@id") or "")
        if nid and nid not in seen:
            seen.add(nid)
            merged.append(n)
    for pg in page_graphs:
        for n in pg.get("@graph", []):
            if not isinstance(n, dict):
                continue
            nid = str(n.get("@id") or "")
            if nid and nid in seen:
                continue
            if nid:
                seen.add(nid)
            merged.append(n)
    return {"@context": "https://schema.org", "@graph": merged}


__all__ = [
    "BUILDER_REGISTRY",
    "build_page_graph",
    "build_site_entities",
    "build_site_entity_graph",
]
