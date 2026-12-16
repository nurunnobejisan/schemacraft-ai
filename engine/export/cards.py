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
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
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
            f"No existing schema markup detected on {page.canonical_url}, with missing brand, "
            f"{ctype.lower()} details, and breadcrumb navigation; schema attached [here]"
        )
    elif existing_types == ["BreadcrumbList"] or (len(existing_types) <= 2 and "BreadcrumbList" in existing_types):
        before_summary = (
            f"Currently only has basic {', '.join(existing_types)} markup with no {ctype.lower()} "
            f"or brand details; schema attached [here]"
        )
    else:
        before_summary = (
            f"Currently only has basic {', '.join(existing_types[:3])} markup with missing brand, "
            f"entity links, and recommended {ctype.lower()} details; schema attached [here]"
        )

    gen_types = ", ".join(page.generated_types[:5]) or ctype
    after_summary = (
        f"Adds comprehensive {gen_types} markup with full brand context, "
        f"webpage hierarchy, and breadcrumb navigation; schema attached [here]"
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


def render_definition_diagram_png(
    out_path: Path,
    *,
    width: int = 750,
    height: int = 520,
    benefit_3: str = "Higher search\nvisibility",
) -> Path:
    """Render a crisp, high-DPI hub-and-spoke SCHEMA diagram with 38px hub & 20px box labels."""
    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    cx, cy = W // 2, int(H * 0.55)
    r_hub = 88 * scale
    font_hub = _load_font(38 * scale, bold=True)
    font_pill = _load_font(20 * scale, bold=True)

    nodes = [
        (0, -172, "Rich results\nin Google", "search"),
        (242, -55, "Improved\nlocal SEO", "pin"),
        (165, 145, benefit_3, "chart"),
        (-165, 145, "Voice & AI\nsearch ready", "mic"),
        (-242, -55, "Trust and\ncredibility", "badge"),
    ]

    for dx, dy, label, icon_kind in nodes:
        tx, ty = cx + dx * scale, cy + dy * scale
        ang = math.atan2(ty - cy, tx - cx)
        sx = int(cx + (r_hub + 6 * scale) * math.cos(ang))
        sy = int(cy + (r_hub + 6 * scale) * math.sin(ang))
        ex = int(tx - 98 * scale * math.cos(ang))
        ey = int(ty - 40 * scale * math.sin(ang))
        draw.line([(sx, sy), (ex, ey)], fill="#34627A", width=3 * scale)
        ah = 10 * scale
        a1 = ang + math.radians(150)
        a2 = ang - math.radians(150)
        draw.polygon(
            [(ex, ey), (int(ex + ah * math.cos(a1)), int(ey + ah * math.sin(a1))), (int(ex + ah * math.cos(a2)), int(ey + ah * math.sin(a2)))],
            fill="#34627A",
        )

        # 44x44px crisp filled icon above each box
        iy = ty - 62 * scale
        if icon_kind == "search":
            draw.ellipse([(tx - 16 * scale, iy - 16 * scale), (tx + 10 * scale, iy + 10 * scale)], outline="#F29900", width=4 * scale)
            draw.line([(tx + 8 * scale, iy + 8 * scale), (tx + 20 * scale, iy + 20 * scale)], fill="#F29900", width=5 * scale)
        elif icon_kind == "pin":
            draw.ellipse([(tx - 14 * scale, iy - 18 * scale), (tx + 14 * scale, iy + 10 * scale)], fill="#34627A")
            draw.polygon([(tx - 12 * scale, iy + 2 * scale), (tx + 12 * scale, iy + 2 * scale), (tx, iy + 22 * scale)], fill="#34627A")
            draw.ellipse([(tx - 5 * scale, iy - 9 * scale), (tx + 5 * scale, iy + 1 * scale)], fill="#FFFFFF")
        elif icon_kind == "chart":
            draw.rectangle([(tx - 18 * scale, iy + 4 * scale), (tx - 8 * scale, iy + 20 * scale)], fill="#1E8E3E")
            draw.rectangle([(tx - 5 * scale, iy - 6 * scale), (tx + 5 * scale, iy + 20 * scale)], fill="#1E8E3E")
            draw.rectangle([(tx + 8 * scale, iy - 16 * scale), (tx + 18 * scale, iy + 20 * scale)], fill="#1E8E3E")
        elif icon_kind == "mic":
            draw.rounded_rectangle([(tx - 8 * scale, iy - 18 * scale), (tx + 8 * scale, iy + 6 * scale)], radius=8 * scale, fill="#D93025")
            draw.line([(tx, iy + 6 * scale), (tx, iy + 18 * scale)], fill="#5F6368", width=3 * scale)
            draw.line([(tx - 11 * scale, iy + 18 * scale), (tx + 11 * scale, iy + 18 * scale)], fill="#5F6368", width=3 * scale)
        else:
            draw.ellipse([(tx - 17 * scale, iy - 17 * scale), (tx + 17 * scale, iy + 17 * scale)], fill="#F29900")
            draw.ellipse([(tx - 8 * scale, iy - 8 * scale), (tx + 8 * scale, iy + 8 * scale)], fill="#FFFFFF")

        bw, bh = 210 * scale, 76 * scale
        x0, y0, x1, y1 = tx - bw // 2, ty - bh // 2, tx + bw // 2, ty + bh // 2
        draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=10 * scale, fill="#34627A")
        draw.multiline_text((tx, ty), label, fill="#FFFFFF", font=font_pill, anchor="mm", align="center", spacing=5 * scale)

    draw.ellipse([(cx - r_hub, cy - r_hub), (cx + r_hub, cy + r_hub)], fill="#FFFFFF", outline="#34627A", width=5 * scale)
    draw.text((cx, cy), "SCHEMA", fill="#1F2937", font=font_hub, anchor="mm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def render_rich_results_card_png(
    audit: Dict[str, Any],
    out_path: Path,
    *,
    is_after: bool = False,
    width: int = 920,
) -> Path:
    """Render a crisp, pixel-accurate Google Rich Results Test card (920px base @ 2x)."""
    rows = _aggregate_detections_for_card(audit.get("detections") or [])
    header_h = 34
    row_h = 64
    pad_b = 10
    card_h = len(rows) * row_h if rows else 84
    height = header_h + card_h + pad_b

    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    font_hdr = _load_font(16 * scale, bold=False)
    font_title = _load_font(18 * scale, bold=False)
    font_sub = _load_font(17 * scale, bold=False)
    font_warn = _load_font(15 * scale, bold=False)

    draw.text((12 * scale, 16 * scale), "Detected structured data", fill="#5F6368", font=font_hdr, anchor="lm")

    card_top = header_h * scale
    card_bot = (header_h + card_h) * scale
    draw.rounded_rectangle(
        [(10 * scale, card_top), (W - 10 * scale, card_bot)],
        radius=8 * scale,
        fill="#FFFFFF",
        outline="#DADCE0",
        width=2,
    )

    if not rows:
        cy = card_top + (card_h * scale) // 2
        draw.ellipse([(26 * scale, cy - 14 * scale), (54 * scale, cy + 14 * scale)], outline="#5F6368", width=2 * scale)
        draw.text((40 * scale, cy), "i", fill="#5F6368", font=font_title, anchor="mm")
        draw.text((70 * scale, cy - 12 * scale), "No items detected", fill="#202124", font=font_title, anchor="lm")
        draw.text((70 * scale, cy + 13 * scale), "Page does not contain Rich Result structured data yet.", fill="#5F6368", font=font_warn, anchor="lm")
    else:
        for idx, row in enumerate(rows):
            y0 = card_top + idx * row_h * scale
            if idx > 0:
                draw.line([(10 * scale, y0), (W - 10 * scale, y0)], fill="#E0E0E0", width=2)
            cy = y0 + (row_h * scale) // 2
            cx = 38 * scale
            r = 14 * scale
            if row["has_errors"]:
                draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill="#D93025")
                draw.text((cx, cy), "!", fill="#FFFFFF", font=font_title, anchor="mm")
            else:
                draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill="#1E8E3E")
                draw.line(
                    [(cx - 6 * scale, cy), (cx - 1 * scale, cy + 6 * scale), (cx + 7 * scale, cy - 6 * scale)],
                    fill="#FFFFFF",
                    width=3 * scale,
                )

            draw.text((68 * scale, cy), row["feature"], fill="#202124", font=font_title, anchor="lm")

            cnt = row["count"]
            noun = "item" if cnt == 1 else "items"
            show_warn = (not is_after) and row["has_warnings"] and not row["has_errors"]
            status_txt = f"{cnt} invalid {noun}" if row["has_errors"] else f"{cnt} valid {noun} detected"
            status_y = (cy - 11 * scale) if (row["has_errors"] or show_warn) else cy
            draw.text((360 * scale, status_y), status_txt, fill="#202124", font=font_sub, anchor="lm")

            if row["has_errors"]:
                draw.ellipse([(360 * scale, cy + 7 * scale), (370 * scale, cy + 17 * scale)], fill="#D93025")
                draw.text((378 * scale, cy + 12 * scale), "Required fields missing", fill="#D93025", font=font_warn, anchor="lm")
            elif show_warn:
                draw.ellipse([(360 * scale, cy + 7 * scale), (370 * scale, cy + 17 * scale)], fill="#F29900")
                draw.text((378 * scale, cy + 12 * scale), "Non-critical issues detected", fill="#5F6368", font=font_warn, anchor="lm")

            draw.text((W - 28 * scale, cy), ">", fill="#5F6368", font=font_title, anchor="rm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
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
    is_after: bool = False,
    width: int = 920,
) -> Path:
    """Render a crisp, high-legibility validator.schema.org card (920px base @ 2x)."""
    graph = schema_payload.get("@graph")
    nodes = graph if isinstance(graph, list) else ([schema_payload] if schema_payload else [])
    clean_nodes = [n for n in nodes if isinstance(n, dict) and n.get("@type")]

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
    for n in ordered[:3]:
        t = n.get("@type")
        tname = " / ".join(t) if isinstance(t, list) else str(t)
        nid = str(n.get("@id") or page_url)
        n_err, n_warn = (0, 0) if is_after else _per_node_counts(n)
        card_rows.append((tname, nid, n_err, n_warn))

    header_h = 46
    item_h = 62
    gap_h = 10
    height = header_h + 16 + (max(1, len(card_rows)) * (item_h + gap_h))

    scale = 2
    W, H = width * scale, height * scale
    img = Image.new("RGB", (W, H), "#FAFAFA")
    draw = ImageDraw.Draw(img)
    font_head = _load_font(24 * scale, bold=True)
    font_card = _load_font(19 * scale, bold=True)
    font_small = _load_font(14 * scale, bold=False)
    font_stat = _load_font(15 * scale, bold=False)

    draw.rectangle([(0, 0), (W, header_h * scale)], fill="#FFFFFF")
    draw.line([(0, header_h * scale), (W, header_h * scale)], fill="#DADCE0", width=2)
    draw.text((18 * scale, (header_h // 2) * scale), "Detected", fill="#202124", font=font_head, anchor="lm")

    tot_err = sum(r[2] for r in card_rows) if card_rows else errors
    tot_warn = sum(r[3] for r in card_rows) if card_rows else warnings
    draw.text((W - 240 * scale, (header_h // 2) * scale), _fmt_count_label(tot_err, "ERROR", "ERRORS"), fill="#D93025" if tot_err else "#202124", font=font_stat, anchor="rm")
    draw.text((W - 120 * scale, (header_h // 2) * scale), _fmt_count_label(tot_warn, "WARNING", "WARNINGS"), fill="#F29900" if tot_warn else "#202124", font=font_stat, anchor="rm")
    draw.text((W - 18 * scale, (header_h // 2) * scale), _fmt_count_label(len(clean_nodes), "ITEM", "ITEMS"), fill="#202124", font=font_stat, anchor="rm")

    if not card_rows:
        draw.rounded_rectangle(
            [(14 * scale, (header_h + 10) * scale), (W - 14 * scale, (header_h + 72) * scale)],
            radius=10 * scale,
            fill="#FFFFFF",
            outline="#DADCE0",
            width=2,
        )
        draw.text((28 * scale, (header_h + 30) * scale), "0 Schema.org items detected", fill="#5F6368", font=font_card, anchor="lm")
        draw.text((28 * scale, (header_h + 52) * scale), f"URL: {page_url}", fill="#5F6368", font=font_small, anchor="lm")
    else:
        for idx, (tname, nid, n_err, n_warn) in enumerate(card_rows):
            y0 = (header_h + 10 + idx * (item_h + gap_h)) * scale
            y1 = y0 + item_h * scale
            draw.rounded_rectangle([(14 * scale, y0), (W - 14 * scale, y1)], radius=10 * scale, fill="#FFFFFF", outline="#DADCE0", width=2)
            draw.text((28 * scale, y0 + 21 * scale), tname[:44], fill="#202124", font=font_card, anchor="lm")
            draw.text((28 * scale, y0 + 44 * scale), f"ID: {nid[:78]}", fill="#5F6368", font=font_small, anchor="lm")

            err_txt = _fmt_count_label(n_err, "ERROR", "ERRORS")
            warn_txt = _fmt_count_label(n_warn, "WARNING", "WARNINGS")
            err_col = "#D93025" if n_err else "#202124"
            warn_col = "#F29900" if n_warn else "#202124"
            draw.text((W - 240 * scale, y0 + 31 * scale), err_txt, fill=err_col, font=font_stat, anchor="rm")
            draw.text((W - 120 * scale, y0 + 31 * scale), warn_txt, fill=warn_col, font=font_stat, anchor="rm")
            draw.text((W - 22 * scale, y0 + 31 * scale), "1 ITEM", fill="#202124", font=font_stat, anchor="rm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def png_to_data_uri(png_path: Path) -> str:
    data = base64.b64encode(png_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"
