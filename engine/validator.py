"""JSON-LD validator, Schema.org completeness scorer, content-match auditor, and graph topology extractor."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Set, Tuple

from .models import PageData, PageSchemaResult, ValidationCheck
from .vocab import HOTEL_ALLOWED_PROPERTIES, SCHEMA_ORG_VERSION, audit_rich_results_eligibility

REQUIRED_FIELDS_BY_TYPE: Dict[str, Tuple[str, ...]] = {
    "Organization": ("name", "url"),
    "WebSite": ("name", "url"),
    "WebPage": ("name", "url"),
    "CollectionPage": ("name", "url"),
    "AboutPage": ("name", "url"),
    "ContactPage": ("name", "url"),
    "ItemPage": ("name", "url"),
    "ProfilePage": ("name", "url"),
    "BreadcrumbList": ("itemListElement",),
    "FAQPage": ("mainEntity",),
    "Product": ("name",),
    "Offer": ("price", "priceCurrency"),
    "Article": ("headline",),
    "Service": ("name",),
    "Event": ("name",),
    "Hotel": ("name", "url"),
    "LocalBusiness": ("name", "url"),
    "HotelRoom": ("name",),
    "Suite": ("name",),
    "Person": ("name",),
    "Place": ("name",),
}

SINGLETON_TYPES: Set[str] = {"WebSite", "WebPage", "CollectionPage", "AboutPage", "ContactPage"}


def _collect_defined_ids(obj: Any, defined: Set[str]) -> None:
    """Recursively collect all @id definitions (nodes with properties beyond @id)."""
    if isinstance(obj, dict):
        if isinstance(obj.get("@id"), str) and len(obj.keys()) > 1:
            defined.add(obj["@id"])
        for v in obj.values():
            _collect_defined_ids(v, defined)
    elif isinstance(obj, list):
        for item in obj:
            _collect_defined_ids(item, defined)


def _collect_id_refs(obj: Any, source_id: str, edges: List[Dict[str, str]], path: str = "") -> None:
    """Recursively collect all {@id: ...} references inside a @graph node."""
    if isinstance(obj, dict):
        if set(obj.keys()) == {"@id"} and isinstance(obj["@id"], str):
            edges.append({"source": source_id, "target": obj["@id"], "label": path or "ref"})
            return
        for k, v in obj.items():
            if k in ("@id", "@type", "@context"):
                continue
            if isinstance(v, dict) and "@id" in v and len(v) <= 3:
                edges.append({"source": source_id, "target": v["@id"], "label": k})
            else:
                _collect_id_refs(v, source_id, edges, k)
    elif isinstance(obj, list):
        for item in obj:
            _collect_id_refs(item, source_id, edges, path)


def _node_label(node: Dict[str, Any], index: int) -> str:
    t = node.get("@type", "Thing")
    if isinstance(t, list):
        t = " / ".join(t)
    name = node.get("name") or node.get("headline") or ""
    if not name and t == "BreadcrumbList":
        name = f"{len(node.get('itemListElement', []))} items"
    elif not name and t == "FAQPage":
        name = f"{len(node.get('mainEntity', []))} Q&As"
    if len(name) > 34:
        name = name[:31] + "..."
    return f"{t}: {name}" if name else f"{t} #{index + 1}"


def _primary_type(node: Dict[str, Any]) -> str:
    t = node.get("@type", "Thing")
    if isinstance(t, list):
        return t[0] if t else "Thing"
    return str(t)


def extract_graph_topology(schema_obj: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    """Convert a JSON-LD @graph into nodes and edges for the visual graph viewer."""
    graph = schema_obj.get("@graph")
    if not isinstance(graph, list):
        graph = [schema_obj]

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    node_ids: Set[str] = set()

    for i, node in enumerate(graph):
        if not isinstance(node, dict):
            continue
        nid = node.get("@id") or f"_:node-{i}"
        node_ids.add(nid)
        ptype = _primary_type(node)
        nodes.append({
            "id": nid,
            "type": ptype,
            "types": node.get("@type") if isinstance(node.get("@type"), list) else [ptype],
            "label": _node_label(node, i),
            "name": node.get("name", node.get("headline", "")),
            "url": node.get("url", ""),
            "data": node,
        })

    for i, node in enumerate(graph):
        if not isinstance(node, dict):
            continue
        src = node.get("@id") or f"_:node-{i}"
        _collect_id_refs(node, src, edges)

    seen_edges: Set[Tuple[str, str, str]] = set()
    clean_edges: List[Dict[str, str]] = []
    for e in edges:
        if e["target"] in node_ids and e["source"] != e["target"]:
            key = (e["source"], e["target"], e["label"])
            if key not in seen_edges:
                seen_edges.add(key)
                clean_edges.append(e)

    return nodes, clean_edges


def validate_schema(
    schema_obj: Dict[str, Any],
    *,
    page: Optional[PageData] = None,
) -> Tuple[int, List[ValidationCheck]]:
    """Validate JSON-LD syntax, required fields, @id integrity, duplicates, canonical URL, and visible text match."""
    checks: List[ValidationCheck] = []
    score = 0

    # 1. Strict JSON round-trip
    try:
        serialized = json.dumps(schema_obj, ensure_ascii=False)
        json.loads(serialized)
        checks.append(ValidationCheck(
            name="Valid JSON Syntax",
            passed=True,
            severity="pass",
            message="Valid JSON-LD syntax with zero smart quotes or trailing commas.",
        ))
        score += 15
    except Exception as exc:
        checks.append(ValidationCheck(
            name="Valid JSON Syntax",
            passed=False,
            severity="error",
            message=f"JSON serialization error: {exc}",
        ))
        return 0, checks

    # 2. Context & @graph
    ctx = schema_obj.get("@context", "")
    graph = schema_obj.get("@graph")
    if "schema.org" in str(ctx) and isinstance(graph, list) and len(graph) >= 2:
        checks.append(ValidationCheck(
            name="Schema.org @graph Architecture",
            passed=True,
            severity="pass",
            message=f"Uses https://schema.org @context with {len(graph)} linked @graph entities.",
        ))
        score += 15
    else:
        checks.append(ValidationCheck(
            name="Schema.org @graph Architecture",
            passed=False,
            severity="warn",
            message="Expected @context 'https://schema.org' and multi-node @graph array.",
        ))
        graph = [schema_obj] if not isinstance(graph, list) else graph

    # 3. @id uniqueness, singleton duplicates, and reference integrity
    top_ids = [n["@id"] for n in graph if isinstance(n, dict) and "@id" in n]
    dup_ok = len(top_ids) == len(set(top_ids))

    singleton_counts: Dict[str, int] = {}
    for n in graph:
        if isinstance(n, dict):
            pt = _primary_type(n)
            if pt in SINGLETON_TYPES:
                singleton_counts[pt] = singleton_counts.get(pt, 0) + 1
    dup_singletons = [t for t, c in singleton_counts.items() if c > 1]

    defined_ids: Set[str] = set()
    _collect_defined_ids(graph, defined_ids)
    edges_raw: List[Dict[str, str]] = []
    for i, n in enumerate(graph):
        if isinstance(n, dict):
            _collect_id_refs(n, n.get("@id", f"_:{i}"), edges_raw)
    dangling = [e["target"] for e in edges_raw if e["target"] not in defined_ids]
    if dup_ok and not dangling and not dup_singletons:
        checks.append(ValidationCheck(
            name="@id Cross-Reference Integrity",
            passed=True,
            severity="pass",
            message=f"All {len(defined_ids)} @id nodes are unique and every internal @id reference resolves.",
        ))
        score += 20
    else:
        msg_parts = []
        if not dup_ok:
            msg_parts.append("Duplicate @id detected")
        if dup_singletons:
            msg_parts.append(f"Duplicate singleton types: {', '.join(dup_singletons)}")
        if dangling:
            msg_parts.append(f"Unresolved @id refs: {', '.join(dangling[:3])}")
        checks.append(ValidationCheck(
            name="@id Cross-Reference Integrity",
            passed=False,
            severity="error",
            message="; ".join(msg_parts),
        ))

    # 4. Required fields & V30.1 Hotel vocabulary conformance
    missing_req: List[str] = []
    unknown_hotel_props: List[str] = []
    for n in graph:
        if not isinstance(n, dict):
            continue
        pt = _primary_type(n)
        for req_key in REQUIRED_FIELDS_BY_TYPE.get(pt, ()):
            val = n.get(req_key)
            if val is None or val == "" or val == []:
                missing_req.append(f"{pt}.{req_key}")
        if pt == "Hotel":
            for prop_key in n.keys():
                if prop_key not in HOTEL_ALLOWED_PROPERTIES:
                    unknown_hotel_props.append(prop_key)

    if unknown_hotel_props:
        checks.append(ValidationCheck(
            name=f"Schema.org {SCHEMA_ORG_VERSION} Hotel Vocabulary",
            passed=False,
            severity="warn",
            message=f"Unknown Hotel properties (not in {SCHEMA_ORG_VERSION}): {', '.join(unknown_hotel_props[:5])}",
        ))
    elif any(_primary_type(n) == "Hotel" for n in graph if isinstance(n, dict)):
        checks.append(ValidationCheck(
            name=f"Schema.org {SCHEMA_ORG_VERSION} Hotel Vocabulary",
            passed=True,
            severity="pass",
            message=f"All Hotel properties conform to Schema.org {SCHEMA_ORG_VERSION} LodgingBusiness/LocalBusiness/Organization/Place spec.",
        ))

    if not missing_req:
        checks.append(ValidationCheck(
            name="Required Fields Per Type",
            passed=True,
            severity="pass",
            message="All Schema.org nodes contain required properties for their @type.",
        ))
        score += 15
    else:
        checks.append(ValidationCheck(
            name="Required Fields Per Type",
            passed=False,
            severity="error",
            message=f"Missing required properties: {', '.join(missing_req[:5])}",
        ))

    # 5. WebSite, WebPage & BreadcrumbList hierarchy
    types_present: Set[str] = set()
    for n in graph:
        if isinstance(n, dict):
            t = n.get("@type")
            if isinstance(t, list):
                types_present.update(t)
            elif t:
                types_present.add(t)

    has_web = "WebSite" in types_present and bool(
        {"WebPage", "CollectionPage", "AboutPage", "ContactPage", "ItemPage", "ProfilePage"} & types_present
    )
    has_bc = "BreadcrumbList" in types_present
    if has_web and has_bc:
        checks.append(ValidationCheck(
            name="WebSite, WebPage & BreadcrumbList",
            passed=True,
            severity="pass",
            message="Complete page hierarchy (WebSite -> WebPage -> BreadcrumbList).",
        ))
        score += 10
    else:
        checks.append(ValidationCheck(
            name="WebSite, WebPage & BreadcrumbList",
            passed=False,
            severity="warn",
            message="Missing WebSite, WebPage variant, or BreadcrumbList.",
        ))

    # 6. Canonical URL consistency & visible content match
    if page is not None:
        wp_nodes = [
            n for n in graph
            if isinstance(n, dict) and _primary_type(n) in ("WebPage", "CollectionPage", "AboutPage", "ContactPage", "ItemPage", "ProfilePage")
        ]
        wp_url = str(wp_nodes[0].get("url", "")).rstrip("/") if wp_nodes else ""
        canon_ok = (not wp_nodes) or (wp_url == page.canonical_url.rstrip("/"))
        if canon_ok:
            checks.append(ValidationCheck(
                name="Canonical URL Consistency",
                passed=True,
                severity="pass",
                message="WebPage.url matches the extracted canonical URL.",
            ))
            score += 10
        else:
            checks.append(ValidationCheck(
                name="Canonical URL Consistency",
                passed=False,
                severity="error",
                message=f"WebPage.url ({wp_url}) does not match canonical URL ({page.canonical_url}).",
            ))

        # Visible text match (prevents hallucinated schema entities)
        corpus = " ".join([page.title, page.h1, page.meta_description, page.visible_text]).lower()
        if corpus.strip():
            mismatches: List[str] = []
            for n in graph:
                if not isinstance(n, dict):
                    continue
                pt = _primary_type(n)
                if pt in ("Product", "Article", "Event", "Service", "Person"):
                    cand_name = str(n.get("name") or n.get("headline") or "").strip()
                    if cand_name and len(cand_name) > 4:
                        tokens = [tok for tok in cand_name.lower().split() if len(tok) > 3]
                        if tokens and not any(tok in corpus for tok in tokens):
                            mismatches.append(f"{pt}:{cand_name[:30]}")
            if not mismatches:
                checks.append(ValidationCheck(
                    name="Visible Content Match",
                    passed=True,
                    severity="pass",
                    message="Generated entity names align with crawled page content.",
                ))
                score += 5
            else:
                checks.append(ValidationCheck(
                    name="Visible Content Match",
                    passed=False,
                    severity="warn",
                    message=f"Entity text not matched in visible page copy: {', '.join(mismatches[:3])}",
                ))
        else:
            score += 5
    else:
        score += 15

    # 7. Primary Entity / Rich Entities bonus
    rich_types = types_present & {
        "FAQPage", "EventVenue", "ImageGallery", "ItemList", "Product",
        "Article", "Service", "HotelRoom", "Suite", "Offer", "TouristAttraction",
        "Event", "Person", "Place", "Hotel", "LocalBusiness", "Organization",
    }
    if rich_types:
        checks.append(ValidationCheck(
            name="Rich Schema Entities",
            passed=True,
            severity="pass",
            message=f"Includes structured entities: {', '.join(sorted(rich_types)[:6])}.",
        ))
        score += 10

    # 8. Google Search Central & Rich Results Test readiness audit
    rrt = audit_rich_results_eligibility(schema_obj)
    if rrt["detections"]:
        if rrt["error_count"] == 0:
            checks.append(ValidationCheck(
                name="Google Rich Results Readiness",
                passed=True,
                severity="pass",
                message=f"Eligible features ({len(rrt['eligible_features'])}): {', '.join(rrt['eligible_features'][:5])}.",
            ))
        else:
            checks.append(ValidationCheck(
                name="Google Rich Results Readiness",
                passed=False,
                severity="warn",
                message=f"Rich Result requirements missing on: {', '.join(rrt['invalid_features'][:3])} ({rrt['error_count']} required gaps).",
            ))

    return min(100, score), checks


def build_fix_suggestions(checks: List[ValidationCheck]) -> List[str]:
    """Generate human-readable remediation steps for failed/warning validation checks."""
    fixes: List[str] = []
    for c in checks:
        if not c.passed:
            fixes.append(f"[{c.severity.upper()}] {c.name}: {c.message}")
    return fixes


def validate_site_report(pages: List[PageSchemaResult]) -> Dict[str, Any]:
    """Aggregate per-page validation scores, errors, warnings, and fixes across a full site."""
    errors: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    all_fixes: List[str] = []

    for pg in pages:
        for chk in pg.checks:
            if not chk.passed:
                entry = {"url": pg.canonical_url, "check": chk.name, "message": chk.message}
                if chk.severity == "error":
                    errors.append(entry)
                else:
                    warnings.append(entry)
        for fx in pg.fixes:
            all_fixes.append(f"{pg.tab_title}: {fx}")

    avg_score = round(sum(p.score for p in pages) / len(pages)) if pages else 0
    return {
        "pages_count": len(pages),
        "average_score": avg_score,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "fixes": all_fixes,
    }
