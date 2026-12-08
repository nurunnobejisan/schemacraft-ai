"""Shared Before/After audit summarizer and high-DPI Rich Results / Schema.org PNG card renderer."""

from __future__ import annotations

import base64
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import quote_plus, urlparse

from PIL import Image, ImageDraw, ImageFont

from ..models import PageSchemaResult
from ..vocab import SCHEMA_ORG_VERSION, audit_rich_results_eligibility

_DISPLAY_FEATURE_NAMES: Dict[str, str] = {
    "Articles": "Articles",
    "Breadcrumb": "Breadcrumbs",
    "Hotel & LodgingBusiness (V30.1)": "Hotel & Lodging",
    "Local business": "Local Business",
    "Store / Merchant organization": "Online Store",
    "Organization (Brand Knowledge Panel)": "Organization",
    "Product snippet & Merchant listing (V30.1)": "Product & Merchant",
    "Profile page": "Profile Page",
    "Event": "Events",
    "Video": "Video",
    "FAQ (Limited in Google Search; valid in Schema.org)": "FAQPage (Schema.org)",
}


def _load_font(size: int, *, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def clean_slide_page_name(tab_title: str) -> str:
    """Convert 'Rooms & Suites Page Schema' into 'Rooms & Suites Page'."""
    name = (tab_title or "Page Schema").strip()
    if name.lower().endswith(" schema"):
        name = name[:-7].strip()
    return name or "Page"


def assign_unique_slide_names(pages: List[PageSchemaResult]) -> List[str]:
    """Ensure every Before/After slide pair gets a distinct, human-readable title (no repeated 'Product Page')."""
    base_names = [clean_slide_page_name(p.tab_title) for p in pages]
    counts = Counter(base_names)
    resolved: List[str] = []
    seen: Counter[str] = Counter()

    for page, base in zip(pages, base_names):
        if counts[base] <= 1:
            candidate = base
        else:
            raw_title = (page.title or "").strip()
            for sep in (" | ", " – ", " - "):
                if sep in raw_title:
                    parts = [pt.strip() for pt in raw_title.split(sep) if pt.strip()]
                    if parts:
                        raw_title = parts[0]
                        break
            if not raw_title or len(raw_title) < 4:
                slug = urlparse(page.canonical_url).path.strip("/").split("/")[-1]
                raw_title = slug.replace("-", " ").replace("_", " ").title() or base
            candidate = raw_title[:56].rstrip()
        seen[candidate] += 1
        if seen[candidate] > 1:
            candidate = f"{candidate} ({seen[candidate]})"
        resolved.append(candidate)
    return resolved


def rich_results_test_url(page_url: str) -> str:
    return f"https://search.google.com/test/rich-results/result?url={quote_plus(page_url)}"


def schema_validator_url(page_url: str) -> str:
    return f"https://validator.schema.org/#url={quote_plus(page_url)}"


def summarize_before_after(page: PageSchemaResult, slide_name: str = "") -> Dict[str, Any]:
    """Compute factual Before (crawled existing markup) and After (@graph) summaries & audits."""
    existing_blocks = page.existing_jsonld or []
    if len(existing_blocks) == 1:
        before_payload: Dict[str, Any] = existing_blocks[0]
    elif existing_blocks:
        nodes: List[Dict[str, Any]] = []
        for b in existing_blocks:
            if isinstance(b.get("@graph"), list):
                nodes.extend(n for n in b["@graph"] if isinstance(n, dict))
            elif isinstance(b, dict):
                nodes.append(b)
        before_payload = {"@context": "https://schema.org", "@graph": nodes}
    else:
        before_payload = {}

    before_audit = audit_rich_results_eligibility(before_payload) if before_payload else {
        "eligible_features": [],
        "invalid_features": [],
        "error_count": 0,
        "warning_count": 0,
        "detections": [],
    }
    after_audit = page.rich_results_audit or audit_rich_results_eligibility(page.schema_obj)

    existing_types = page.existing_types or []
    ctype = page.canonical_type or page.page_type or "Page"
    if not existing_types:
        before_summary = (
            f"No existing JSON-LD detected on {page.canonical_url}; missing site entity graph, "
            f"{ctype} markup, and Rich Results metadata; test links attached [here]."
        )
    elif existing_types == ["BreadcrumbList"] or (len(existing_types) <= 2 and "BreadcrumbList" in existing_types):
        missing_names = ", ".join(m.field for m in page.needs_input[:3]) or f"{ctype} properties"
        before_summary = (
            f"Only includes {', '.join(existing_types)} markup, with no rich {ctype} entity details "
            f"or connected @id graph ({missing_names} missing); live check [here]."
        )
    else:
        before_summary = (
            f"Existing markup covers {', '.join(existing_types[:4])} in isolation without connected "
            f"@graph entity links; full audit details [here]."
        )

    eligible_after = after_audit.get("eligible_features") or []
    gen_types = ", ".join(page.generated_types[:6]) or ctype
    after_summary = (
        f"Adds connected Schema.org {SCHEMA_ORG_VERSION} @graph ({len(page.graph_nodes)} entities: {gen_types}), "
        f"scoring {page.score}/100 with {len(eligible_after)} eligible Rich Result features; "
        f"implemented schema attached [here]."
    )

    return {
        "slide_base_name": slide_name or clean_slide_page_name(page.tab_title),
        "before_summary": before_summary,
        "after_summary": after_summary,
        "before_payload": before_payload,
        "before_audit": before_audit,
        "after_audit": after_audit,
        "rrt_url": rich_results_test_url(page.canonical_url),
        "validator_url": schema_validator_url(page.canonical_url),
    }


def _aggregate_detections_for_card(detections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    grouped: Dict[str, Dict[str, Any]] = {}
    for det in detections:
        raw_feat = det.get("feature", "Structured Data")
        feat = _DISPLAY_FEATURE_NAMES.get(raw_feat, raw_feat)
        entry = grouped.setdefault(
            feat,
            {"feature": feat, "count": 0, "has_warnings": False, "has_errors": False},
        )
        entry["count"] += 1
        if det.get("missing_recommended"):
            entry["has_warnings"] = True
        if not det.get("eligible", True):
            entry["has_errors"] = True
    return list(grouped.values())[:4]


def _fmt_count_label(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def render_rich_results_card_png(
    audit: Dict[str, Any],
    out_path: Path,
    *,
    width: int = 1280,
) -> Path:
    """Render a crisp 2x high-DPI Google Rich Results Test scorecard PNG."""
    rows = _aggregate_detections_for_card(audit.get("detections") or [])
    row_h = 84
    pad_y = 14
    height = max(168, pad_y * 2 + (len(rows) * row_h if rows else 140))

    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_title = _load_font(28, bold=True)
    font_sub = _load_font(22, bold=False)
    font_warn = _load_font(19, bold=False)

    draw.rectangle([(1, 1), (width - 2, height - 2)], outline="#DADCE0", width=2)

    if not rows:
        draw.ellipse([(38, 46), (82, 90)], outline="#5F6368", width=4)
        draw.text((55, 53), "i", fill="#5F6368", font=font_title)
        draw.text((108, 42), "No Rich Result items detected", fill="#202124", font=font_title)
        draw.text((108, 84), "Deploy the linked Schema.org @graph to enable Google Search enhancements.", fill="#5F6368", font=font_sub)
    else:
        for idx, row in enumerate(rows):
            y0 = pad_y + idx * row_h
            if idx > 0:
                draw.line([(24, y0), (width - 24, y0)], fill="#E8EAED", width=2)
            cy = y0 + row_h // 2
            cx = 52
            if row["has_errors"]:
                draw.ellipse([(cx - 17, cy - 17), (cx + 17, cy + 17)], fill="#D93025")
                draw.text((cx - 5, cy - 16), "!", fill="#FFFFFF", font=font_title)
            else:
                draw.ellipse([(cx - 17, cy - 17), (cx + 17, cy + 17)], fill="#188038")
                draw.line([(cx - 8, cy), (cx - 2, cy + 7), (cx + 9, cy - 7)], fill="#FFFFFF", width=4)

            draw.text((92, cy - 16), row["feature"], fill="#202124", font=font_title)

            cnt = row["count"]
            noun = "item" if cnt == 1 else "items"
            status_txt = f"{cnt} invalid {noun}" if row["has_errors"] else f"{cnt} valid {noun} detected"
            text_y = cy - 26 if (row["has_warnings"] or row["has_errors"]) else cy - 13
            draw.text((620, text_y), status_txt, fill="#202124", font=font_sub)

            if row["has_errors"]:
                draw.ellipse([(620, cy + 10), (634, cy + 24)], fill="#D93025")
                draw.text((644, cy + 5), "Required property missing", fill="#D93025", font=font_warn)
            elif row["has_warnings"]:
                draw.ellipse([(620, cy + 10), (634, cy + 24)], fill="#E37400")
                draw.text((644, cy + 5), "Optional enhancements available", fill="#5F6368", font=font_warn)

            draw.text((width - 54, cy - 18), ">", fill="#5F6368", font=font_title)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def _per_node_counts(node: Dict[str, Any]) -> Tuple[int, int]:
    node_audit = audit_rich_results_eligibility({"@context": "https://schema.org", "@graph": [node]})
    return int(node_audit.get("error_count", 0)), int(node_audit.get("warning_count", 0))


def render_schema_validator_card_png(
    schema_payload: Dict[str, Any],
    page_url: str,
    out_path: Path,
    *,
    errors: int = 0,
    warnings: int = 0,
    width: int = 1280,
) -> Path:
    """Render a crisp 2x high-DPI Schema.org Validator summary card with honest per-node counts."""
    graph = schema_payload.get("@graph")
    nodes = graph if isinstance(graph, list) else ([schema_payload] if schema_payload else [])
    clean_nodes = [n for n in nodes if isinstance(n, dict) and n.get("@type")]

    # Prioritize primary page/product/business node first in card display
    ordered = sorted(
        clean_nodes,
        key=lambda n: 0 if n.get("@type") in ("Product", "Hotel", "Store", "LocalBusiness", "Article", "Event", "FAQPage") else 1,
    )

    card_rows: List[Tuple[str, str, int, int]] = []
    for n in ordered[:3]:
        t = n.get("@type")
        tname = " / ".join(t) if isinstance(t, list) else str(t)
        nid = str(n.get("@id") or page_url)
        n_err, n_warn = _per_node_counts(n)
        card_rows.append((tname, nid, n_err, n_warn))

    primary_label = card_rows[0][0] if card_rows else "No Schema Detected"

    header_h = 68
    item_h = 92
    height = header_h + 28 + (max(1, len(card_rows)) * (item_h + 14))

    img = Image.new("RGB", (width, height), "#F8F9FA")
    draw = ImageDraw.Draw(img)
    font_head = _load_font(28, bold=True)
    font_card = _load_font(25, bold=True)
    font_small = _load_font(20, bold=False)

    draw.rectangle([(1, 1), (width - 2, height - 2)], outline="#DADCE0", width=2)
    draw.rectangle([(2, 2), (width - 3, header_h)], fill="#FFFFFF")
    draw.line([(2, header_h), (width - 3, header_h)], fill="#E0E0E0", width=2)
    draw.text((28, 18), primary_label[:38], fill="#202124", font=font_head)
    draw.text((width - 150, 20), f"All ({len(clean_nodes)})", fill="#3C4043", font=font_card)

    if not card_rows:
        draw.rounded_rectangle([(26, header_h + 18), (width - 26, header_h + 114)], radius=10, fill="#FFFFFF", outline="#DADCE0", width=2)
        draw.text((48, header_h + 34), "0 Schema.org items detected", fill="#5F6368", font=font_card)
        draw.text((48, header_h + 72), f"URL: {page_url[:78]}", fill="#5F6368", font=font_small)
    else:
        for idx, (tname, nid, n_err, n_warn) in enumerate(card_rows):
            y0 = header_h + 18 + idx * (item_h + 14)
            y1 = y0 + item_h
            draw.rounded_rectangle([(26, y0), (width - 26, y1)], radius=10, fill="#FFFFFF", outline="#DADCE0", width=2)
            draw.text((48, y0 + 14), tname[:38], fill="#202124", font=font_card)
            draw.text((48, y0 + 52), f"ID: {nid[:68]}", fill="#5F6368", font=font_small)

            err_txt = _fmt_count_label(n_err, "ERROR", "ERRORS")
            warn_txt = _fmt_count_label(n_warn, "WARNING", "WARNINGS")
            err_col = "#D93025" if n_err else "#188038"
            warn_col = "#E37400" if n_warn else "#5F6368"
            draw.text((width - 390, y0 + 32), err_txt, fill=err_col, font=font_small)
            draw.text((width - 220, y0 + 32), warn_txt, fill=warn_col, font=font_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def png_to_data_uri(png_path: Path) -> str:
    data = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"
