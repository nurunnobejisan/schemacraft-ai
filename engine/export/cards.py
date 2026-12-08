"""Shared Before/After audit summarizer and pixel-clean Rich Results / Schema.org PNG card renderer."""

from __future__ import annotations

import base64
import math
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
    "Hotel & LodgingBusiness (V30.1)": "Hotels",
    "Local business": "Local businesses",
    "Store / Merchant organization": "Store & Merchant",
    "Organization (Brand Knowledge Panel)": "Organization",
    "Product snippet & Merchant listing (V30.1)": "Product snippets",
    "Profile page": "Profile page",
    "Event": "Events",
    "Video": "Videos",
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
    """Convert 'Rooms & Suites Page Schema' into 'Rooms & Suites page'."""
    name = (tab_title or "Page Schema").strip()
    if name.lower().endswith(" schema"):
        name = name[:-7].strip()
    return name or "Page"


def assign_unique_slide_names(pages: List[PageSchemaResult]) -> List[str]:
    """Ensure every Before/After slide pair gets a distinct, human-readable title."""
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
    """Build crisp agency-style Before and After descriptions matching the reference deck."""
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
            f"No existing schema markup detected on {page.canonical_url}, with missing entity details, "
            f"{ctype} attributes, and breadcrumb graph links; the schema is attached [here]"
        )
    elif existing_types == ["BreadcrumbList"] or (len(existing_types) <= 2 and "BreadcrumbList" in existing_types):
        missing_names = ", ".join(m.field for m in page.needs_input[:3]) or f"structured {ctype.lower()} details"
        before_summary = (
            f"Only includes {', '.join(existing_types)} markup, with no page-specific {ctype.lower()} content, "
            f"brand details, or connected @graph entities ({missing_names} missing); the schema is attached [here]"
        )
    else:
        before_summary = (
            f"Limited {', '.join(existing_types[:3])} markup with isolated nodes and missing @id entity links "
            f"or recommended {SCHEMA_ORG_VERSION} attributes; the schema is attached [here]"
        )

    gen_types = ", ".join(page.generated_types[:6]) or ctype
    after_summary = (
        f"Adds comprehensive {gen_types} markup ({len(page.graph_nodes)} linked @graph entities) "
        f"with full brand context, webpage hierarchy, and breadcrumb markup; the schema is attached [here]"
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


def render_definition_diagram_png(out_path: Path, *, width: int = 860, height: int = 480) -> Path:
    """Render the clean SCHEMA central hub & 5 spokes illustration matching Slide 2."""
    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_hub = _load_font(28, bold=True)
    font_pill = _load_font(16, bold=True)

    cx, cy = width // 2, height // 2 + 24
    r_hub = 88

    spokes = [
        (0, -150, "Rich results\nin Google"),
        (185, -45, "Improved\nlocal SEO"),
        (135, 130, "Higher search\nvisibility"),
        (-135, 130, "Voice & AI\nsearch ready"),
        (-185, -45, "Trust and\ncredibility"),
    ]

    for dx, dy, label in spokes:
        tx, ty = cx + dx, cy + dy
        ang = math.atan2(ty - cy, tx - cx)
        sx = int(cx + (r_hub + 6) * math.cos(ang))
        sy = int(cy + (r_hub + 6) * math.sin(ang))
        ex = int(tx - 68 * math.cos(ang))
        ey = int(ty - 32 * math.sin(ang))
        draw.line([(sx, sy), (ex, ey)], fill="#2B5B75", width=3)

        # Pill box
        bw, bh = 176, 56
        x0, y0, x1, y1 = tx - bw // 2, ty - bh // 2, tx + bw // 2, ty + bh // 2
        draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=6, fill="#356884")
        lines = label.split("\n")
        for li, line in enumerate(lines):
            draw.text((x0 + 18, y0 + 9 + li * 20), line, fill="#FFFFFF", font=font_pill)

    # Central SCHEMA circle
    draw.ellipse([(cx - r_hub, cy - r_hub), (cx + r_hub, cy + r_hub)], fill="#FFFFFF", outline="#2B5B75", width=4)
    draw.text((cx - 58, cy - 16), "SCHEMA", fill="#1A1A1A", font=font_hub)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_rich_results_card_png(
    audit: Dict[str, Any],
    out_path: Path,
    *,
    width: int = 1280,
) -> Path:
    """Render an edge-clean Google Rich Results Test scorecard PNG (no harsh outer double box)."""
    rows = _aggregate_detections_for_card(audit.get("detections") or [])
    row_h = 84
    pad_y = 8
    height = max(144, pad_y * 2 + (len(rows) * row_h if rows else 120))

    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_title = _load_font(27, bold=False)
    font_sub = _load_font(22, bold=False)
    font_warn = _load_font(19, bold=False)

    if not rows:
        draw.line([(16, 4), (width - 16, 4)], fill="#E8EAED", width=2)
        draw.ellipse([(32, 34), (72, 74)], outline="#5F6368", width=4)
        draw.text((48, 39), "i", fill="#5F6368", font=font_title)
        draw.text((96, 36), "No items detected", fill="#202124", font=font_title)
        draw.text((96, 76), "Page does not contain Rich Result structured data yet.", fill="#5F6368", font=font_sub)
        draw.line([(16, height - 4), (width - 16, height - 4)], fill="#E8EAED", width=2)
    else:
        for idx, row in enumerate(rows):
            y0 = pad_y + idx * row_h
            draw.line([(16, y0), (width - 16, y0)], fill="#E8EAED", width=2)
            cy = y0 + row_h // 2
            cx = 46
            if row["has_errors"]:
                draw.ellipse([(cx - 17, cy - 17), (cx + 17, cy + 17)], fill="#D93025")
                draw.text((cx - 5, cy - 16), "!", fill="#FFFFFF", font=font_title)
            else:
                draw.ellipse([(cx - 17, cy - 17), (cx + 17, cy + 17)], fill="#1E8E3E")
                draw.line([(cx - 8, cy), (cx - 2, cy + 7), (cx + 9, cy - 7)], fill="#FFFFFF", width=4)

            draw.text((88, cy - 15), row["feature"], fill="#202124", font=font_title)

            cnt = row["count"]
            noun = "item" if cnt == 1 else "items"
            status_txt = f"{cnt} invalid {noun}" if row["has_errors"] else f"{cnt} valid {noun} detected"
            text_y = cy - 25 if (row["has_warnings"] or row["has_errors"]) else cy - 13
            draw.text((610, text_y), status_txt, fill="#202124", font=font_sub)

            if row["has_errors"]:
                draw.ellipse([(610, cy + 10), (623, cy + 23)], fill="#D93025")
                draw.text((633, cy + 5), "Required fields missing", fill="#D93025", font=font_warn)
            elif row["has_warnings"]:
                draw.ellipse([(610, cy + 10), (623, cy + 23)], fill="#F29900")
                draw.text((633, cy + 5), "Non-critical issues detected", fill="#5F6368", font=font_warn)

            draw.text((width - 48, cy - 17), ">", fill="#5F6368", font=font_title)
        draw.line([(16, pad_y + len(rows) * row_h), (width - 16, pad_y + len(rows) * row_h)], fill="#E8EAED", width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def _per_node_counts(node: Dict[str, Any]) -> Tuple[int, int]:
    """Return Schema.org Validator-equivalent (errors, warnings) per node without inflating optional Search enhancements."""
    node_audit = audit_rich_results_eligibility({"@context": "https://schema.org", "@graph": [node]})
    errs = int(node_audit.get("error_count", 0))
    return errs, 0


def render_schema_validator_card_png(
    schema_payload: Dict[str, Any],
    page_url: str,
    out_path: Path,
    *,
    errors: int = 0,
    warnings: int = 0,
    width: int = 1280,
) -> Path:
    """Render an edge-clean Schema Markup Validator card matching validator.schema.org."""
    graph = schema_payload.get("@graph")
    nodes = graph if isinstance(graph, list) else ([schema_payload] if schema_payload else [])
    clean_nodes = [n for n in nodes if isinstance(n, dict) and n.get("@type")]

    ordered = sorted(
        clean_nodes,
        key=lambda n: 0 if n.get("@type") in ("Product", "Hotel", "Store", "LocalBusiness", "Article", "Event", "FAQPage", "WebSite") else 1,
    )

    card_rows: List[Tuple[str, str, int, int]] = []
    for n in ordered[:2]:
        t = n.get("@type")
        tname = " / ".join(t) if isinstance(t, list) else str(t)
        nid = str(n.get("@id") or page_url)
        n_err, n_warn = _per_node_counts(n)
        card_rows.append((tname, nid, n_err, n_warn))

    primary_label = card_rows[0][0] if card_rows else "No Schema Detected"

    header_h = 66
    item_h = 98
    height = header_h + 24 + (max(1, len(card_rows)) * (item_h + 14))

    img = Image.new("RGB", (width, height), "#FAFAFA")
    draw = ImageDraw.Draw(img)
    font_head = _load_font(30, bold=False)
    font_card = _load_font(25, bold=True)
    font_small = _load_font(20, bold=False)

    # Top bar matching validator.schema.org
    draw.rectangle([(0, 0), (width, header_h)], fill="#FFFFFF")
    draw.line([(0, header_h), (width, header_h)], fill="#E0E0E0", width=2)
    draw.text((22, 14), primary_label[:38], fill="#202124", font=font_head)
    draw.text((width - 150, 20), f"All ({len(clean_nodes)})", fill="#3C4043", font=font_card)

    if not card_rows:
        draw.rounded_rectangle([(20, header_h + 16), (width - 20, header_h + 116)], radius=10, fill="#FFFFFF", outline="#E0E0E0", width=2)
        draw.text((42, header_h + 32), "0 Schema.org items detected", fill="#5F6368", font=font_card)
        draw.text((42, header_h + 70), f"URL: {page_url[:78]}", fill="#5F6368", font=font_small)
    else:
        for idx, (tname, nid, n_err, n_warn) in enumerate(card_rows):
            y0 = header_h + 16 + idx * (item_h + 14)
            y1 = y0 + item_h
            draw.rounded_rectangle([(20, y0), (width - 20, y1)], radius=10, fill="#FFFFFF", outline="#DADCE0", width=2)
            draw.text((42, y0 + 16), tname[:38], fill="#202124", font=font_card)
            draw.text((42, y0 + 56), f"ID: {nid[:68]}", fill="#5F6368", font=font_small)

            err_txt = _fmt_count_label(n_err, "ERROR", "ERRORS")
            warn_txt = _fmt_count_label(n_warn, "WARNING", "WARNINGS")
            err_col = "#D93025" if n_err else "#3C4043"
            warn_col = "#E37400" if n_warn else "#3C4043"
            draw.text((width - 395, y0 + 36), err_txt, fill=err_col, font=font_small)
            draw.text((width - 220, y0 + 36), warn_txt, fill=warn_col, font=font_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def png_to_data_uri(png_path: Path) -> str:
    data = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"
