"""Generate interconnected Schema.org @graph JSON-LD payloads for each crawled page."""

from __future__ import annotations

from typing import Any, Dict, List, Set

from .builders import build_page_graph, build_site_entity_graph
from .export.markdown import build_recommended_snippets
from .models import ClassificationResult, PageExtract, PageSchemaResult, SiteProfile
from .validator import build_fix_suggestions, extract_graph_topology, validate_schema
from .vocab import audit_rich_results_eligibility


def _flatten_types(blocks: List[Dict[str, Any]]) -> List[str]:
    types: List[str] = []
    seen: Set[str] = set()
    for b in blocks:
        nodes = b.get("@graph", [b]) if isinstance(b.get("@graph"), list) else [b]
        for n in nodes:
            if not isinstance(n, dict):
                continue
            t = n.get("@type")
            tlist = t if isinstance(t, list) else ([t] if t else [])
            for item in tlist:
                if item not in seen:
                    seen.add(item)
                    types.append(str(item))
    return types


def generate_page_schema(
    profile: SiteProfile,
    page: PageExtract,
    *,
    classification: ClassificationResult | None = None,
) -> PageSchemaResult:
    """Build a validated Schema.org @graph JSON-LD document for a single page."""
    schema_obj, script_html, cls, missing = build_page_graph(profile, page, classification=classification)
    score, checks = validate_schema(schema_obj, page=page)
    fixes = build_fix_suggestions(checks)
    nodes, edges = extract_graph_topology(schema_obj)
    rrt_audit = audit_rich_results_eligibility(schema_obj)

    existing_types = _flatten_types(page.existing_jsonld)
    generated_types = _flatten_types([schema_obj])

    res = PageSchemaResult(
        tab_title=page.tab_title or cls.tab_title,
        page_type=page.page_type or cls.page_type,
        canonical_type=cls.canonical_type,
        confidence=cls.confidence,
        classification_reasons=cls.reasons,
        canonical_url=page.canonical_url,
        redirected_from=page.redirected_from,
        title=page.title,
        meta_description=page.meta_description,
        schema_obj=schema_obj,
        script_html=script_html,
        score=score,
        checks=checks,
        needs_input=missing,
        fixes=fixes,
        existing_types=existing_types,
        generated_types=generated_types,
        existing_jsonld=page.existing_jsonld,
        rich_results_audit=rrt_audit,
        graph_nodes=nodes,
        graph_edges=edges,
    )
    res.recommended_snippets = build_recommended_snippets(res)
    return res


__all__ = ["build_site_entity_graph", "generate_page_schema"]
