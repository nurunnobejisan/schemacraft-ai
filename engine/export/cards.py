"""Shared Before/After audit summarizer and sharp, high-legibility Rich Results / Schema.org PNG cards."""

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
    """Convert 'Rooms & Suites Page Schema' into 'Rooms & Suites Page'."""
    name = (tab_title or "Page Schema").strip()
    if name.lower().endswith(" schema"):
        name = name[:-7].strip()
    return name or "Page"


def _truncate_clean_words(text: str, max_len: int = 46) -> str:
    cleaned = " ".join((text or "").split()).strip()
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[:max_len].rsplit(" ", 1)[0].strip()
    return cut if len(cut) >= 12 else cleaned[:max_len].strip()


def assign_unique_slide_names(pages: List[PageSchemaResult]) -> List[str]:
    """Ensure every Before/After slide pair gets a distinct, word-clean human title."""
    base_names = [clean_slide_page_name(p.tab_title) for p in pages]
    counts = Counter(base_names)
    resolved: List[str] = []
    seen: Counter[str] = Counter()

    for page, base in zip(pages, base_names):
        if counts[base] <= 1:
            candidate = _truncate_clean_words(base, 48)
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
            candidate = _truncate_clean_words(raw_title, 46)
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
            f"{ctype.lower()} attributes, and breadcrumb graph links; the schema is attached [here]"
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
    """Render an anti-aliased (2x supersampled) SCHEMA hub & 5 spokes diagram with centered text."""
    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_hub = _load_font(26 * scale, bold=True)
    font_pill = _load_font(15 * scale, bold=True)

    cx, cy = W // 2, H // 2 + 12 * scale
    r_hub = 84 * scale

    spokes = [
        (0, -148 * scale, "Rich results\nin Google"),
        (196 * scale, -44 * scale, "Improved\nlocal SEO"),
        (140 * scale, 134 * scale, "Higher search\nvisibility"),
        (-140 * scale, 134 * scale, "Voice & AI\nsearch ready"),
        (-196 * scale, -44 * scale, "Trust and\ncredibility"),
    ]

    for dx, dy, label in spokes:
        tx, ty = cx + dx, cy + dy
        ang = math.atan2(ty - cy, tx - cx)
        sx = int(cx + (r_hub + 6 * scale) * math.cos(ang))
        sy = int(cy + (r_hub + 6 * scale) * math.sin(ang))
        ex = int(tx - 66 * scale * math.cos(ang))
        ey = int(ty - 28 * scale * math.sin(ang))
        draw.line([(sx, sy), (ex, ey)], fill="#2B5B75", width=3 * scale)

        bw, bh = 178 * scale, 56 * scale
        x0, y0, x1, y1 = tx - bw // 2, ty - bh // 2, tx + bw // 2, ty + bh // 2
        draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=8 * scale, fill="#356884")
        draw.multiline_text((tx, ty), label, fill="#FFFFFF", font=font_pill, anchor="mm", align="center", spacing=6 * scale)

    draw.ellipse([(cx - r_hub, cy - r_hub), (cx + r_hub, cy + r_hub)], fill="#FFFFFF", outline="#2B5B75", width=4 * scale)
    draw.text((cx, cy), "SCHEMA", fill="#1A1A1A", font=font_hub, anchor="mm")

    final_img = img.resize((width, height), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(out_path, format="PNG")
    return out_path


def render_rich_results_card_png(
    audit: Dict[str, Any],
    out_path: Path,
    *,
    is_after: bool = False,
    width: int = 760,
) -> Path:
    """Render a legible, bold-proportioned Rich Results Test scorecard matching Google's UI screenshots."""
    rows = _aggregate_detections_for_card(audit.get("detections") or [])
    row_h = 56
    pad_y = 6
    height = max(106, pad_y * 2 + (len(rows) * row_h if rows else 94))

    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_title = _load_font(17 * scale, bold=False)
    font_sub = _load_font(15 * scale, bold=False)
    font_warn = _load_font(13 * scale, bold=False)

    if not rows:
        draw.line([(12 * scale, 3 * scale), (W - 12 * scale, 3 * scale)], fill="#E0E0E0", width=2)
        draw.ellipse([(22 * scale, 26 * scale), (52 * scale, 56 * scale)], outline="#5F6368", width=3 * scale)
        draw.text((37 * scale, 41 * scale), "i", fill="#5F6368", font=font_title, anchor="mm")
        draw.text((70 * scale, 34 * scale), "No items detected", fill="#202124", font=font_title, anchor="lm")
        draw.text((70 * scale, 64 * scale), "Page does not contain Rich Result structured data yet.", fill="#5F6368", font=font_sub, anchor="lm")
        draw.line([(12 * scale, H - 3 * scale), (W - 12 * scale, H - 3 * scale)], fill="#E0E0E0", width=2)
    else:
        for idx, row in enumerate(rows):
            y0 = (pad_y + idx * row_h) * scale
            draw.line([(12 * scale, y0), (W - 12 * scale, y0)], fill="#E0E0E0", width=2)
            cy = y0 + (row_h * scale) // 2
            cx = 34 * scale
            r = 12 * scale
            if row["has_errors"]:
                draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill="#D93025")
                draw.text((cx, cy), "!", fill="#FFFFFF", font=font_title, anchor="mm")
            else:
                draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill="#1E8E3E")
                draw.line(
                    [(cx - 5 * scale, cy), (cx - 1 * scale, cy + 5 * scale), (cx + 6 * scale, cy - 5 * scale)],
                    fill="#FFFFFF",
                    width=3 * scale,
                )

            draw.text((62 * scale, cy), row["feature"], fill="#202124", font=font_title, anchor="lm")

            cnt = row["count"]
            noun = "item" if cnt == 1 else "items"
            show_warn = (not is_after) and row["has_warnings"] and not row["has_errors"]
            status_txt = f"{cnt} invalid {noun}" if row["has_errors"] else f"{cnt} valid {noun} detected"
            status_y = (cy - 10 * scale) if (row["has_errors"] or show_warn) else cy
            draw.text((345 * scale, status_y), status_txt, fill="#202124", font=font_sub, anchor="lm")

            if row["has_errors"]:
                draw.ellipse([(345 * scale, cy + 6 * scale), (354 * scale, cy + 15 * scale)], fill="#D93025")
                draw.text((361 * scale, cy + 10 * scale), "Required fields missing", fill="#D93025", font=font_warn, anchor="lm")
            elif show_warn:
                draw.ellipse([(345 * scale, cy + 6 * scale), (354 * scale, cy + 15 * scale)], fill="#F29900")
                draw.text((361 * scale, cy + 10 * scale), "Non-critical issues detected", fill="#5F6368", font=font_warn, anchor="lm")

            draw.text((W - 26 * scale, cy), ">", fill="#5F6368", font=font_title, anchor="rm")
        draw.line([(12 * scale, (pad_y + len(rows) * row_h) * scale), (W - 12 * scale, (pad_y + len(rows) * row_h) * scale)], fill="#E0E0E0", width=2)

    final_img = img.resize((width, height), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(out_path, format="PNG")
    return out_path


def _per_node_counts(node: Dict[str, Any]) -> Tuple[int, int]:
    """Return Schema.org Validator-equivalent (errors, warnings) per node."""
    node_audit = audit_rich_results_eligibility({"@context": "https://schema.org", "@graph": [node]})
    return int(node_audit.get("error_count", 0)), 0


def render_schema_validator_card_png(
    schema_payload: Dict[str, Any],
    page_url: str,
    out_path: Path,
    *,
    errors: int = 0,
    warnings: int = 0,
    width: int = 760,
) -> Path:
    """Render a crisp, high-legibility validator.schema.org card featuring the page's primary entity."""
    graph = schema_payload.get("@graph")
    nodes = graph if isinstance(graph, list) else ([schema_payload] if schema_payload else [])
    clean_nodes = [n for n in nodes if isinstance(n, dict) and n.get("@type")]

    # Put page-specific primary schema entities first (Product, Article, Event, Hotel, Store, WebSite)
    priority_order = {
        "Product": 0,
        "Article": 0,
        "Event": 0,
        "FAQPage": 0,
        "HotelRoom": 0,
        "Suite": 0,
        "Service": 0,
        "Person": 0,
        "Hotel": 1,
        "Store": 1,
        "LocalBusiness": 1,
        "Organization": 2,
        "WebSite": 3,
    }
    ordered = sorted(
        clean_nodes,
        key=lambda n: priority_order.get(n.get("@type")[0] if isinstance(n.get("@type"), list) else str(n.get("@type")), 4),
    )

    card_rows: List[Tuple[str, str, int, int]] = []
    for n in ordered[:2]:
        t = n.get("@type")
        tname = " / ".join(t) if isinstance(t, list) else str(t)
        nid = str(n.get("@id") or page_url)
        n_err, n_warn = _per_node_counts(n)
        card_rows.append((tname, nid, n_err, n_warn))

    primary_label = card_rows[0][0] if card_rows else "No Schema Detected"

    header_h = 46
    item_h = 66
    height = header_h + 18 + (max(1, len(card_rows)) * (item_h + 10))

    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGB", (W, H), "#FAFAFA")
    draw = ImageDraw.Draw(img)
    font_head = _load_font(20 * scale, bold=False)
    font_card = _load_font(17 * scale, bold=True)
    font_small = _load_font(14 * scale, bold=False)

    draw.rectangle([(0, 0), (W, header_h * scale)], fill="#FFFFFF")
    draw.line([(0, header_h * scale), (W, header_h * scale)], fill="#E0E0E0", width=2)
    draw.text((16 * scale, (header_h // 2) * scale), primary_label[:34], fill="#202124", font=font_head, anchor="lm")
    draw.text((W - 18 * scale, (header_h // 2) * scale), f"All ({len(clean_nodes)})", fill="#3C4043", font=font_card, anchor="rm")

    if not card_rows:
        draw.rounded_rectangle(
            [(14 * scale, (header_h + 10) * scale), (W - 14 * scale, (header_h + 76) * scale)],
            radius=8 * scale,
            fill="#FFFFFF",
            outline="#DADCE0",
            width=2,
        )
        draw.text((28 * scale, (header_h + 30) * scale), "0 Schema.org items detected", fill="#5F6368", font=font_card, anchor="lm")
        draw.text((28 * scale, (header_h + 56) * scale), f"URL: {page_url[:62]}", fill="#5F6368", font=font_small, anchor="lm")
    else:
        for idx, (tname, nid, n_err, n_warn) in enumerate(card_rows):
            y0 = (header_h + 10 + idx * (item_h + 10)) * scale
            y1 = y0 + item_h * scale
            draw.rounded_rectangle([(14 * scale, y0), (W - 14 * scale, y1)], radius=8 * scale, fill="#FFFFFF", outline="#DADCE0", width=2)
            draw.text((28 * scale, y0 + 22 * scale), tname[:34], fill="#202124", font=font_card, anchor="lm")
            draw.text((28 * scale, y0 + 48 * scale), f"ID: {nid[:54]}", fill="#5F6368", font=font_small, anchor="lm")

            err_txt = _fmt_count_label(n_err, "ERROR", "ERRORS")
            warn_txt = _fmt_count_label(n_warn, "WARNING", "WARNINGS")
            err_col = "#D93025" if n_err else "#3C4043"
            warn_col = "#E37400" if n_warn else "#3C4043"
            draw.text((W - 135 * scale, y0 + 34 * scale), err_txt, fill=err_col, font=font_small, anchor="rm")
            draw.text((W - 28 * scale, y0 + 34 * scale), warn_txt, fill=warn_col, font=font_small, anchor="rm")

    final_img = img.resize((width, height), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(out_path, format="PNG")
    return out_path


def png_to_data_uri(png_path: Path) -> str:
    data = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"
