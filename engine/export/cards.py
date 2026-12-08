"""Shared Before/After audit summarizer and visual Rich Results / Schema.org PNG card renderer."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus

from PIL import Image, ImageDraw, ImageFont

from ..models import PageSchemaResult
from ..vocab import SCHEMA_ORG_VERSION, audit_rich_results_eligibility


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
    """Convert 'Rooms & Suites Page Schema' into 'Rooms & Suites Page' for slide titles."""
    name = (tab_title or "Page Schema").strip()
    if name.lower().endswith(" schema"):
        name = name[:-7].strip()
    return name or "Page"


def rich_results_test_url(page_url: str) -> str:
    return f"https://search.google.com/test/rich-results/result?url={quote_plus(page_url)}"


def schema_validator_url(page_url: str) -> str:
    return f"https://validator.schema.org/#url={quote_plus(page_url)}"


def summarize_before_after(page: PageSchemaResult) -> Dict[str, Any]:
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
            f"{ctype} markup, and structured attributes."
        )
    elif existing_types == ["BreadcrumbList"] or (len(existing_types) <= 2 and "BreadcrumbList" in existing_types):
        missing_names = ", ".join(m.field for m in page.needs_input[:3]) or f"{ctype} properties"
        before_summary = (
            f"Only includes {', '.join(existing_types)} markup, with no rich {ctype} entity details "
            f"or connected site-wide @id graph ({missing_names} missing); live test links attached [here]."
        )
    else:
        before_summary = (
            f"Existing markup covers {', '.join(existing_types[:4])} with limited @graph linking; "
            f"recommended {SCHEMA_ORG_VERSION} & Rich Results properties remain incomplete; details [here]."
        )

    eligible_after = after_audit.get("eligible_features") or []
    gen_types = ", ".join(page.generated_types[:6]) or ctype
    after_summary = (
        f"Adds connected {SCHEMA_ORG_VERSION} @graph ({len(page.graph_nodes)} entities: {gen_types}), "
        f"achieving {page.score}/100 validation score and {len(eligible_after)} eligible Rich Result categories; "
        f"implemented schema attached [here]."
    )

    return {
        "slide_base_name": clean_slide_page_name(page.tab_title),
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
        feat = det.get("feature", "Structured Data")
        entry = grouped.setdefault(
            feat,
            {"feature": feat, "count": 0, "has_warnings": False, "has_errors": False},
        )
        entry["count"] += 1
        if det.get("missing_recommended"):
            entry["has_warnings"] = True
        if not det.get("eligible", True):
            entry["has_errors"] = True
    return list(grouped.values())[:5]


def render_rich_results_card_png(
    audit: Dict[str, Any],
    out_path: Path,
    *,
    width: int = 920,
) -> Path:
    """Render a crisp Google Rich Results Test scorecard PNG matching official Search Console styling."""
    rows = _aggregate_detections_for_card(audit.get("detections") or [])
    row_h = 62
    pad_y = 14
    height = max(130, pad_y * 2 + (len(rows) * row_h if rows else 96))

    img = Image.new("RGB", (width, height), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_title = _load_font(22, bold=True)
    font_sub = _load_font(17, bold=False)
    font_warn = _load_font(15, bold=False)

    # Outer subtle card border
    draw.rectangle([(1, 1), (width - 2, height - 2)], outline="#DADCE0", width=2)

    if not rows:
        draw.ellipse([(28, 36), (58, 66)], outline="#5F6368", width=3)
        draw.text((40, 41), "i", fill="#5F6368", font=font_title)
        draw.text((78, 32), "No Rich Result items detected", fill="#202124", font=font_title)
        draw.text((78, 66), "Deploy Schema.org JSON-LD @graph to unlock Search enhancements.", fill="#5F6368", font=font_sub)
    else:
        for idx, row in enumerate(rows):
            y0 = pad_y + idx * row_h
            if idx > 0:
                draw.line([(16, y0), (width - 16, y0)], fill="#EAECEF", width=1)
            cy = y0 + row_h // 2
            cx = 40
            if row["has_errors"]:
                draw.ellipse([(cx - 13, cy - 13), (cx + 13, cy + 13)], fill="#D93025")
                draw.text((cx - 4, cy - 13), "!", fill="#FFFFFF", font=font_title)
            else:
                draw.ellipse([(cx - 13, cy - 13), (cx + 13, cy + 13)], fill="#1E8E3E")
                draw.line([(cx - 6, cy), (cx - 1, cy + 5), (cx + 7, cy - 5)], fill="#FFFFFF", width=3)

            feat_name = row["feature"]
            if len(feat_name) > 28:
                feat_name = feat_name[:25] + "..."
            draw.text((70, cy - 13), feat_name, fill="#202124", font=font_title)

            cnt = row["count"]
            noun = "item" if cnt == 1 else "items"
            status_txt = f"{cnt} invalid {noun}" if row["has_errors"] else f"{cnt} valid {noun} detected"
            text_y = cy - 20 if (row["has_warnings"] or row["has_errors"]) else cy - 11
            draw.text((465, text_y), status_txt, fill="#202124", font=font_sub)

            if row["has_errors"]:
                draw.ellipse([(465, cy + 9), (475, cy + 19)], fill="#D93025")
                draw.text((483, cy + 5), "Required fields missing", fill="#D93025", font=font_warn)
            elif row["has_warnings"]:
                draw.ellipse([(465, cy + 9), (475, cy + 19)], fill="#F29900")
                draw.text((483, cy + 5), "Recommended enhancements available", fill="#5F6368", font=font_warn)

            draw.text((width - 42, cy - 14), ">", fill="#5F6368", font=font_title)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_schema_validator_card_png(
    schema_payload: Dict[str, Any],
    page_url: str,
    out_path: Path,
    *,
    errors: int = 0,
    warnings: int = 0,
    width: int = 920,
) -> Path:
    """Render a crisp Schema.org Validator (validator.schema.org) summary card PNG."""
    graph = schema_payload.get("@graph")
    nodes = graph if isinstance(graph, list) else ([schema_payload] if schema_payload else [])
    clean_nodes = [n for n in nodes if isinstance(n, dict) and n.get("@type")]

    primary_label = "No Schema Detected"
    card_rows: List[Tuple[str, str]] = []
    for n in clean_nodes[:3]:
        t = n.get("@type")
        tname = " / ".join(t) if isinstance(t, list) else str(t)
        nid = str(n.get("@id") or page_url)
        card_rows.append((tname, nid))
    if card_rows:
        primary_label = card_rows[0][0]

    header_h = 54
    item_h = 74
    height = header_h + 24 + (max(1, len(card_rows)) * (item_h + 10))

    img = Image.new("RGB", (width, height), "#F8F9FA")
    draw = ImageDraw.Draw(img)
    font_head = _load_font(24, bold=False)
    font_card = _load_font(20, bold=True)
    font_small = _load_font(16, bold=False)

    draw.rectangle([(1, 1), (width - 2, height - 2)], outline="#DADCE0", width=2)
    draw.rectangle([(2, 2), (width - 3, header_h)], fill="#FFFFFF")
    draw.line([(2, header_h), (width - 3, header_h)], fill="#E0E0E0", width=1)
    draw.text((22, 13), primary_label[:38], fill="#202124", font=font_head)
    draw.text((width - 135, 16), f"All ({len(clean_nodes)})", fill="#3C4043", font=font_card)

    if not card_rows:
        draw.rounded_rectangle([(20, header_h + 16), (width - 20, header_h + 90)], radius=8, fill="#FFFFFF", outline="#DADCE0", width=2)
        draw.text((38, header_h + 30), "0 Schema.org items detected", fill="#5F6368", font=font_card)
        draw.text((38, header_h + 58), f"URL: {page_url[:70]}", fill="#5F6368", font=font_small)
    else:
        for idx, (tname, nid) in enumerate(card_rows):
            y0 = header_h + 14 + idx * (item_h + 10)
            y1 = y0 + item_h
            draw.rounded_rectangle([(20, y0), (width - 20, y1)], radius=8, fill="#FFFFFF", outline="#DADCE0", width=2)
            draw.text((38, y0 + 11), tname[:36], fill="#202124", font=font_card)
            draw.text((38, y0 + 42), f"ID: {nid[:68]}", fill="#5F6368", font=font_small)
            err_col = "#D93025" if errors else "#3C4043"
            warn_col = "#E37400" if warnings else "#3C4043"
            draw.text((width - 310, y0 + 24), f"{errors} ERRORS", fill=err_col, font=font_small)
            draw.text((width - 175, y0 + 24), f"{warnings} WARNINGS", fill=warn_col, font=font_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def png_to_data_uri(png_path: Path) -> str:
    data = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"
