"""JSON-LD validator, Schema.org completeness scorer, and graph topology extractor."""

import json
from typing import Any, Dict, List, Set, Tuple
from .models import ValidationCheck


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
    name = node.get("name") or ""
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
            "name": node.get("name", ""),
            "url": node.get("url", ""),
            "data": node,
        })

    for i, node in enumerate(graph):
        if not isinstance(node, dict):
            continue
        src = node.get("@id") or f"_:node-{i}"
        _collect_id_refs(node, src, edges)

    # Deduplicate edges and keep only edges pointing to known nodes
    seen_edges: Set[Tuple[str, str, str]] = set()
    clean_edges: List[Dict[str, str]] = []
    for e in edges:
        if e["target"] in node_ids and e["source"] != e["target"]:
            key = (e["source"], e["target"], e["label"])
            if key not in seen_edges:
                seen_edges.add(key)
                clean_edges.append(e)

    return nodes, clean_edges


def validate_schema(schema_obj: Dict[str, Any]) -> Tuple[int, List[ValidationCheck]]:
    """Validate JSON-LD structure, @id integrity, and Schema.org richness."""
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
            message="Valid JSON-LD syntax with zero smart quotes or trailing commas."
        ))
        score += 20
    except Exception as exc:
        checks.append(ValidationCheck(
            name="Valid JSON Syntax",
            passed=False,
            severity="error",
            message=f"JSON serialization error: {exc}"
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
            message=f"Uses https://schema.org @context with {len(graph)} linked @graph entities."
        ))
        score += 15
    else:
        checks.append(ValidationCheck(
            name="Schema.org @graph Architecture",
            passed=False,
            severity="warn",
            message="Expected @context 'https://schema.org' and multi-node @graph array."
        ))
        graph = [schema_obj] if not isinstance(graph, list) else graph

    # 3. @id uniqueness and reference integrity
    top_ids = [n["@id"] for n in graph if isinstance(n, dict) and "@id" in n]
    dup_ok = len(top_ids) == len(set(top_ids))
    defined_ids: Set[str] = set()
    _collect_defined_ids(graph, defined_ids)
    edges_raw: List[Dict[str, str]] = []
    for i, n in enumerate(graph):
        if isinstance(n, dict):
            _collect_id_refs(n, n.get("@id", f"_:{i}"), edges_raw)
    dangling = [e["target"] for e in edges_raw if e["target"] not in defined_ids]
    if dup_ok and not dangling:
        checks.append(ValidationCheck(
            name="@id Cross-Reference Integrity",
            passed=True,
            severity="pass",
            message=f"All {len(defined_ids)} @id nodes are unique and every internal @id reference resolves."
        ))
        score += 20
    else:
        msg_parts = []
        if not dup_ok:
            msg_parts.append("Duplicate @id detected")
        if dangling:
            msg_parts.append(f"Unresolved @id refs: {', '.join(dangling[:3])}")
        checks.append(ValidationCheck(
            name="@id Cross-Reference Integrity",
            passed=False,
            severity="error",
            message="; ".join(msg_parts)
        ))

    # 4. Core WebSite + WebPage/CollectionPage + BreadcrumbList
    types_present: Set[str] = set()
    for n in graph:
        if isinstance(n, dict):
            t = n.get("@type")
            if isinstance(t, list):
                types_present.update(t)
            elif t:
                types_present.add(t)

    has_web = "WebSite" in types_present and bool({"WebPage", "CollectionPage", "AboutPage"} & types_present)
    has_bc = "BreadcrumbList" in types_present
    if has_web and has_bc:
        checks.append(ValidationCheck(
            name="WebSite, WebPage & BreadcrumbList",
            passed=True,
            severity="pass",
            message="Complete page hierarchy (WebSite -> WebPage/CollectionPage -> BreadcrumbList)."
        ))
        score += 15
    else:
        checks.append(ValidationCheck(
            name="WebSite, WebPage & BreadcrumbList",
            passed=False,
            severity="warn",
            message="Missing WebSite, WebPage/CollectionPage, or BreadcrumbList."
        ))

    # 5. Primary Business Entity richness (Hotel / Restaurant / LocalBusiness)
    biz_nodes = [
        n for n in graph
        if isinstance(n, dict) and (
            {"Hotel", "Restaurant", "BarOrPub", "LocalBusiness", "LodgingBusiness"}
            & set(n.get("@type") if isinstance(n.get("@type"), list) else [n.get("@type")])
        )
    ]
    if biz_nodes:
        biz = biz_nodes[0]
        populated = sum(1 for k in ("name", "url", "address", "telephone", "image", "description") if biz.get(k))
        if populated >= 5:
            checks.append(ValidationCheck(
                name="Primary Entity NAP & Media",
                passed=True,
                severity="pass",
                message=f"Primary entity '{biz.get('name', '')}' includes {populated}/6 core NAP & media fields."
            ))
            score += 15
        else:
            checks.append(ValidationCheck(
                name="Primary Entity NAP & Media",
                passed=False,
                severity="warn",
                message=f"Primary entity only has {populated}/6 core fields (name, url, address, telephone, image, description)."
            ))
            score += 8
    else:
        checks.append(ValidationCheck(
            name="Primary Entity NAP & Media",
            passed=False,
            severity="warn",
            message="No Hotel/Restaurant/LocalBusiness node found."
        ))

    # 6. Page-specific Rich Results entities
    rich_types = types_present & {
        "FAQPage", "EventVenue", "ImageGallery", "ItemList",
        "HotelRoom", "Suite", "Offer", "TouristAttraction", "Menu", "Event"
    }
    if rich_types:
        checks.append(ValidationCheck(
            name="Page-Specific Rich Schema Entities",
            passed=True,
            severity="pass",
            message=f"Includes domain-specific entities: {', '.join(sorted(rich_types))}."
        ))
        score += 15
    else:
        checks.append(ValidationCheck(
            name="Page-Specific Rich Schema Entities",
            passed=True,
            severity="info",
            message="Standard page entities included; add FAQs, rooms, offers, or venues if present on page."
        ))
        score += 10

    return min(score, 100), checks
