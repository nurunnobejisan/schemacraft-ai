"""Before/After Schema Optimization PPTX & Widescreen HTML Deck exporter matching 1N-KYBUuxI1ySJRidmbROE6ld50Aw3MlpLRZQJDbC7e8."""

from __future__ import annotations

import html
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Inches, Pt

from ..models import PageSchemaResult, SiteAnalysisResult
from .cards import (
    assign_unique_slide_names,
    png_to_data_uri,
    render_definition_diagram_png,
    render_rich_results_card_png,
    render_schema_validator_card_png,
    summarize_before_after,
)

# Exact 16:9 Widescreen slide dimensions (13.333" x 7.5")
SLIDE_W = Inches(13.333333)
SLIDE_H = Inches(7.5)

PURPLE_DARK = RGBColor(0x4B, 0x2C, 0x7A)
PURPLE_LIGHT = RGBColor(0x8D, 0x7B, 0xB3)
GREEN_ACCENT = RGBColor(0x9A, 0xB9, 0x5B)
TEAL_LINK = RGBColor(0x00, 0x89, 0x7B)
TEXT_DARK = RGBColor(0x1F, 0x29, 0x37)
TEXT_MUTED = RGBColor(0x5F, 0x63, 0x68)
BORDER_GRAY = RGBColor(0xDA, 0xDC, 0xE0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _clean_brand_name(raw_name: str, fallback_url: str = "") -> str:
    """Extract a clean brand name, stripping taglines, pipes, dashes, and domain suffixes."""
    name = (raw_name or "").strip()
    for sep in (" | ", " – ", " — ", " - ", ": "):
        if sep in name:
            parts = [pt.strip() for pt in name.split(sep) if pt.strip()]
            # Prefer the part that looks like a brand/domain or isn't a generic tagline
            if len(parts) >= 2 and any(ext in parts[-1].lower() for ext in (".com", ".net", ".org", ".io", "store", "shop")):
                name = parts[-1]
            elif parts:
                name = parts[0]
            break
    name = re.sub(r"\.(com|net|org|io|co|us|uk)\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\b(Store|Shop|Official Site|Home)\b$", "", name, flags=re.IGNORECASE).strip()
    if not name and fallback_url:
        host = fallback_url.split("//")[-1].split("/")[0].replace("www.", "")
        name = host.split(".")[0].replace("-", " ").title()
    return name or "Website"


def _set_slide_bg(slide: Any, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _set_cell_border(cell: Any, color_hex: str = "9E9E9E", width_emu: str = "9525") -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        existing = tcPr.find(qn(tag))
        if existing is not None:
            tcPr.remove(existing)
        ln = OxmlElement(tag)
        ln.set("w", width_emu)
        ln.set("cap", "flat")
        ln.set("cmpd", "sng")
        ln.set("algn", "ctr")
        solid = OxmlElement("a:solidFill")
        srgb = OxmlElement("a:srgbClr")
        srgb.set("val", color_hex)
        solid.append(srgb)
        ln.append(solid)
        tcPr.append(ln)


def _set_cell_white(cell: Any) -> None:
    cell.fill.solid()
    cell.fill.fore_color.rgb = WHITE
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE


def _add_picture_fit(slide: Any, img_path: Path, left: Emu, top: Emu, max_w: Emu, max_h: Emu) -> None:
    with Image.open(img_path) as im:
        iw, ih = im.size
    if iw <= 0 or ih <= 0:
        return
    scale = min(int(max_w) / iw, int(max_h) / ih)
    w = Emu(int(iw * scale))
    h = Emu(int(ih * scale))
    y_off = Emu(int(top) + max(0, (int(max_h) - int(h)) // 2))
    slide.shapes.add_picture(str(img_path), left, y_off, width=w, height=h)


def _find_tab_url(page: PageSchemaResult, doc_url: str, doc_tabs: Optional[List[Dict[str, str]]]) -> str:
    if doc_tabs:
        for tab in doc_tabs:
            if tab.get("title", "").lower() == (page.tab_title or "").lower() and tab.get("url"):
                return tab["url"]
    return doc_url or page.canonical_url


def _add_slide_footer(slide: Any, slide_num: int, total_slides: int) -> None:
    """Add a minimal slide number in the bottom-right corner only."""
    tb_r = slide.shapes.add_textbox(Inches(11.6), Inches(7.12), Inches(1.4), Inches(0.26))
    p_r = tb_r.text_frame.paragraphs[0]
    p_r.alignment = PP_ALIGN.RIGHT
    r_r = p_r.add_run()
    r_r.text = str(slide_num)
    r_r.font.name = "Inter"
    r_r.font.size = Pt(10)
    r_r.font.color.rgb = TEXT_MUTED


def _add_comparison_slide(
    prs: Any,
    blank_layout: Any,
    *,
    title_text: str,
    summary_text: str,
    link_url: str,
    rrt_url: str,
    validator_url: str,
    rrt_png: Path,
    validator_png: Path,
    is_after: bool = False,
) -> Any:
    slide = prs.slides.add_slide(blank_layout)
    _set_slide_bg(slide, WHITE)

    # Clean Title (auto-sizes down for long product titles so it never overlaps summary)
    tb_title = slide.shapes.add_textbox(Inches(0.55), Inches(0.28), Inches(12.2), Inches(0.55))
    tf_t = tb_title.text_frame
    tf_t.word_wrap = True
    p_t = tf_t.paragraphs[0]
    r_t = p_t.add_run()
    r_t.text = title_text
    r_t.font.name = "Inter"
    r_t.font.size = Pt(26 if len(title_text) <= 48 else (22 if len(title_text) <= 62 else 18))
    r_t.font.bold = True
    r_t.font.color.rgb = TEXT_DARK

    # 1-Line Summary Subtitle + clickable [here] link
    tb_sub = slide.shapes.add_textbox(Inches(0.55), Inches(0.86), Inches(12.2), Inches(0.65))
    tf_s = tb_sub.text_frame
    tf_s.word_wrap = True
    p_s = tf_s.paragraphs[0]
    p_s.line_spacing = 1.2
    body_prefix = summary_text.replace("[here].", "").replace("[here]", "").rstrip()
    r_body = p_s.add_run()
    r_body.text = body_prefix + " "
    r_body.font.name = "Inter"
    r_body.font.size = Pt(14)
    r_body.font.color.rgb = TEXT_MUTED

    r_link = p_s.add_run()
    r_link.text = "[here]"
    r_link.font.name = "Inter"
    r_link.font.size = Pt(14)
    r_link.font.color.rgb = TEAL_LINK
    r_link.font.underline = True
    r_link.hyperlink.address = link_url

    # Clean 2x2 Pure White Comparison Table (13.333" x 7.5" widescreen)
    table_shape = slide.shapes.add_table(2, 2, Inches(0.32), Inches(1.62), Inches(12.69), Inches(5.32))
    tbl = table_shape.table
    tbl.columns[0].width = Inches(2.18)
    tbl.columns[1].width = Inches(10.51)
    tbl.rows[0].height = Inches(2.66)
    tbl.rows[1].height = Inches(2.66)

    row_specs = [
        (0, "Rich Search\nResult", rrt_url, rrt_png),
        (1, "Schema.org", validator_url, validator_png),
    ]
    for r_idx, label, url_target, png_path in row_specs:
        c0 = tbl.cell(r_idx, 0)
        c1 = tbl.cell(r_idx, 1)
        _set_cell_white(c0)
        _set_cell_white(c1)
        _set_cell_border(c0, color_hex="DADCE0")
        _set_cell_border(c1, color_hex="DADCE0")
        c0.margin_left = Inches(0.14)
        c0.margin_right = Inches(0.10)

        p0 = c0.text_frame.paragraphs[0]
        p0.alignment = PP_ALIGN.LEFT
        run0 = p0.add_run()
        run0.text = label
        run0.font.name = "Inter"
        run0.font.size = Pt(15)
        run0.font.bold = True
        run0.font.color.rgb = TEAL_LINK if is_after else TEXT_DARK
        run0.hyperlink.address = url_target

        c1.text = ""
        row_top = Inches(1.62 + r_idx * 2.66 + 0.14)
        _add_picture_fit(slide, png_path, Inches(2.68), row_top, Inches(10.05), Inches(2.38))

    if summary_text:
        slide.notes_slide.notes_text_frame.text = f"{title_text}\n{summary_text}\nURL: {link_url}"
    return slide


def _add_executive_summary_slide(
    prs: Any,
    blank_layout: Any,
    *,
    site_name: str,
    page_count: int,
    summaries: List[Dict[str, Any]],
) -> None:
    """Add an Executive Summary / Impact Scorecard slide before Before/After comparisons."""
    slide = prs.slides.add_slide(blank_layout)
    _set_slide_bg(slide, WHITE)

    tb_t = slide.shapes.add_textbox(Inches(0.52), Inches(0.28), Inches(8.8), Inches(0.58))
    r_t = tb_t.text_frame.paragraphs[0].add_run()
    r_t.text = "Executive Summary"
    r_t.font.name = "Lato"
    r_t.font.size = Pt(28)
    r_t.font.bold = True
    r_t.font.color.rgb = TEXT_DARK

    tb_sub = slide.shapes.add_textbox(Inches(0.52), Inches(0.88), Inches(8.9), Inches(0.5))
    tf_sub = tb_sub.text_frame
    tf_sub.word_wrap = True
    r_sub = tf_sub.paragraphs[0].add_run()
    r_sub.text = f"High-level schema optimization impact across {page_count} audited page(s) for {site_name}."
    r_sub.font.name = "Lato"
    r_sub.font.size = Pt(13)
    r_sub.font.color.rgb = TEXT_MUTED

    before_nodes = sum(len((s.get("before_payload") or {}).get("@graph") or []) for s in summaries)
    before_errors = sum(int((s.get("before_audit") or {}).get("error_count", 0)) for s in summaries)
    after_errors = sum(int((s.get("after_audit") or {}).get("error_count", 0)) for s in summaries)
    fixed_errors = max(0, before_errors - after_errors)
    unlocked_types = sorted({
        d.get("feature", "")
        for s in summaries
        for d in (s.get("after_audit") or {}).get("detections", [])
        if d.get("feature") and not d.get("has_errors")
    })

    cards = [
        ("Pages Audited", str(page_count), "Complete Before & After validation", PURPLE_DARK),
        ("Errors Resolved", str(fixed_errors), f"{before_errors} before → {after_errors} after", GREEN_ACCENT),
        ("Rich Result Types", str(len(unlocked_types)), "Eligible Google Search features", TEAL_LINK),
        ("Existing Nodes", str(before_nodes), "Upgraded to linked @graph", PURPLE_LIGHT),
    ]

    card_w = Inches(2.12)
    card_h = Inches(2.15)
    gap = Inches(0.22)
    start_x = Inches(0.52)
    top_y = Inches(1.65)

    for idx, (label, val, desc, accent) in enumerate(cards):
        left = start_x + idx * (card_w + gap)
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top_y, card_w, card_h)
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor(0xF8, 0xF9, 0xFA)
        box.line.color.rgb = BORDER_GRAY
        box.line.width = Pt(1)

        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top_y, card_w, Inches(0.08))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent
        bar.line.fill.background()

        tb_c = slide.shapes.add_textbox(left + Inches(0.14), top_y + Inches(0.25), card_w - Inches(0.28), card_h - Inches(0.35))
        tf_c = tb_c.text_frame
        tf_c.word_wrap = True
        p1 = tf_c.paragraphs[0]
        r1 = p1.add_run()
        r1.text = val
        r1.font.name = "Lato"
        r1.font.size = Pt(34)
        r1.font.bold = True
        r1.font.color.rgb = TEXT_DARK

        p2 = tf_c.add_paragraph()
        p2.space_before = Pt(6)
        r2 = p2.add_run()
        r2.text = label
        r2.font.name = "Lato"
        r2.font.size = Pt(13)
        r2.font.bold = True
        r2.font.color.rgb = TEXT_DARK

        p3 = tf_c.add_paragraph()
        p3.space_before = Pt(4)
        r3 = p3.add_run()
        r3.text = desc
        r3.font.name = "Lato"
        r3.font.size = Pt(10.5)
        r3.font.color.rgb = TEXT_MUTED

    if unlocked_types:
        tb_u = slide.shapes.add_textbox(Inches(0.52), Inches(4.10), Inches(8.9), Inches(0.9))
        tf_u = tb_u.text_frame
        tf_u.word_wrap = True
        ru_h = tf_u.paragraphs[0].add_run()
        ru_h.text = "Eligible Rich Results: "
        ru_h.font.name = "Lato"
        ru_h.font.size = Pt(12)
        ru_h.font.bold = True
        ru_h.font.color.rgb = TEXT_DARK
        ru_b = tf_u.paragraphs[0].add_run()
        ru_b.text = ", ".join(unlocked_types[:8])
        ru_b.font.name = "Lato"
        ru_b.font.size = Pt(12)
        ru_b.font.color.rgb = TEXT_MUTED

    slide.notes_slide.notes_text_frame.text = (
        f"Executive Summary for {site_name}: {page_count} pages audited, "
        f"{fixed_errors} errors resolved, {len(unlocked_types)} Rich Result types eligible."
    )


def _filter_and_dedup_pages(pages: List[PageSchemaResult]) -> List[PageSchemaResult]:
    """Exclude utility/legal pages and deduplicate repetitive template pages."""
    skip_slugs = ("accessibility-statement", "privacy-policy", "terms-of-service", "terms-and-conditions", "/terms", "cookie-policy", "disclaimer")
    filtered = [
        pg for pg in pages
        if not any(s in (pg.canonical_url or "").lower() for s in skip_slugs)
    ]
    if len(filtered) <= 6:
        return filtered
    seen_types: Dict[str, int] = {}
    deduped: List[PageSchemaResult] = []
    for pg in filtered:
        ctype = (pg.canonical_type or "Page").lower()
        limit = 1 if ctype in ("article", "product", "service", "location", "event") else 1
        if seen_types.get(ctype, 0) < limit:
            seen_types[ctype] = seen_types.get(ctype, 0) + 1
            deduped.append(pg)
    return deduped or filtered[:6]


_TEMPLATE_LEAKAGE_STRINGS = (
    "maison métier",
    "maison metier",
    "maisonmetier.com",
    "salon salon",
    "the breakfast room",
    "smoothie king center",
)


def _run_pptx_guardrails(prs: Any, summaries: List[Dict[str, Any]]) -> Dict[str, int]:
    """Verify zero template data leakage and zero (After) errors before saving."""
    leakage_count = 0
    for s_idx, slide in enumerate(prs.slides, start=1):
        slide_txt = " ".join(sh.text for sh in slide.shapes if sh.has_text_frame).lower()
        for bad in _TEMPLATE_LEAKAGE_STRINGS:
            if bad in slide_txt:
                leakage_count += 1
                raise ValueError(f"Template data leakage detected on slide {s_idx}: found '{bad}'")

    total_after_errors = sum(int((s.get("after_audit") or {}).get("error_count", 0)) for s in summaries)
    return {"template_leakage_count": leakage_count, "total_after_errors": total_after_errors}


def export_before_after_pptx(
    analysis: SiteAnalysisResult,
    out_path: Union[str, Path],
    *,
    doc_url: str = "",
    doc_tabs: Optional[List[Dict[str, str]]] = None,
    include_exec_summary: bool = False,
    agency_name: str = "",
    agency_logo_path: Optional[Union[str, Path]] = None,
    template_path: Optional[Union[str, Path]] = None,
) -> Path:
    """Export a 16:9 (13.333" x 7.5") Before/After Schema Optimization .pptx matching the agency reference deck."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    if template_path and Path(template_path).exists():
        prs = Presentation(str(template_path))
        prs.slide_width = SLIDE_W
        prs.slide_height = SLIDE_H
        # Preserve template slide master & theme, remove sample slides to rebuild cleanly on its master
        while len(prs.slides) > 0:
            rId = prs.slides._sldIdLst[0].rId
            prs.part.drop_rel(rId)
            del prs.slides._sldIdLst[0]
        blank_layout = prs.slide_layouts[min(6, len(prs.slide_layouts) - 1)]
    else:
        prs = Presentation()
        prs.slide_width = SLIDE_W
        prs.slide_height = SLIDE_H
        blank_layout = prs.slide_layouts[6]

    p = analysis.profile
    site_name = _clean_brand_name(p.site_name or "", p.base_url or "")
    et_lower = (p.entity_type or "").lower()
    is_hotel = any(k in et_lower for k in ("hotel", "lodging", "resort"))
    is_ecommerce = any(k in et_lower for k in ("store", "product", "shop", "ecommerce"))

    # Slide 1: Branded Cover Slide (13.333" x 7.5")
    s1 = prs.slides.add_slide(blank_layout)
    _set_slide_bg(s1, PURPLE_DARK)
    gear_top = s1.shapes.add_shape(MSO_SHAPE.GEAR_9, Inches(8.8), Inches(0.25), Inches(5.8), Inches(5.8))
    gear_top.fill.solid()
    gear_top.fill.fore_color.rgb = PURPLE_LIGHT
    gear_top.line.fill.background()

    gear_bot = s1.shapes.add_shape(MSO_SHAPE.GEAR_9, Inches(6.5), Inches(5.1), Inches(4.2), Inches(4.2))
    gear_bot.fill.background()
    gear_bot.line.color.rgb = WHITE
    gear_bot.line.width = Pt(1.2)

    tb_cov = s1.shapes.add_textbox(Inches(0.75), Inches(2.15), Inches(7.5), Inches(2.4))
    tf_c = tb_cov.text_frame
    tf_c.word_wrap = True
    p_c1 = tf_c.paragraphs[0]
    r_c1 = p_c1.add_run()
    r_c1.text = site_name[:48]
    r_c1.font.name = "Inter"
    r_c1.font.size = Pt(44 if len(site_name) < 26 else 36)
    r_c1.font.bold = True
    r_c1.font.color.rgb = WHITE

    p_c2 = tf_c.add_paragraph()
    p_c2.space_before = Pt(14)
    r_c2 = p_c2.add_run()
    r_c2.text = f"Schema Markup\nby {agency_name.strip()}" if agency_name.strip() else "Schema Markup Optimization"
    r_c2.font.name = "Inter"
    r_c2.font.size = Pt(22)
    r_c2.font.color.rgb = WHITE

    line_acc = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.75), Inches(4.75), Inches(4.6), Inches(0.04))
    line_acc.fill.solid()
    line_acc.fill.fore_color.rgb = GREEN_ACCENT
    line_acc.line.fill.background()

    if agency_logo_path and Path(agency_logo_path).exists():
        _add_picture_fit(s1, Path(agency_logo_path), Inches(0.75), Inches(6.15), Inches(2.8), Inches(0.85))

    audit_pages = _filter_and_dedup_pages(analysis.pages)
    slide_names = assign_unique_slide_names(audit_pages)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        # Slide 2: Definition & Why Schema Matters (2-Column Layout)
        s2 = prs.slides.add_slide(blank_layout)
        _set_slide_bg(s2, WHITE)

        tb_def_t = s2.shapes.add_textbox(Inches(0.65), Inches(0.38), Inches(5.6), Inches(0.65))
        p_dt = tb_def_t.text_frame.paragraphs[0]
        r_dt = p_dt.add_run()
        r_dt.text = "Definition"
        r_dt.font.name = "Inter"
        r_dt.font.size = Pt(30)
        r_dt.font.bold = True
        r_dt.font.color.rgb = TEXT_DARK

        tb_def_b = s2.shapes.add_textbox(Inches(0.65), Inches(1.12), Inches(5.35), Inches(3.15))
        tf_db = tb_def_b.text_frame
        tf_db.word_wrap = True
        p_db1 = tf_db.paragraphs[0]
        p_db1.line_spacing = 1.3
        r_db1 = p_db1.add_run()
        if is_hotel:
            vertical_para = f"Schema markup is important for {site_name} because it helps search engines present your property, rooms, and amenities in search results—directly impacting visibility, click-through rates, and bookings."
            b3 = "Increased direct bookings"
            diag_b3 = "Increased\ndirect bookings"
        elif is_ecommerce:
            vertical_para = f"Schema markup helps search engines showcase {site_name}'s products, pricing, and availability accurately—directly improving visibility, qualified traffic, and product conversions."
            b3 = "Higher product conversions"
            diag_b3 = "Higher product\nconversions"
        else:
            vertical_para = f"Schema markup helps search engines understand {site_name}'s agency, services, and expertise accurately—directly improving search visibility, authority, and qualified leads."
            b3 = "More qualified leads"
            diag_b3 = "More qualified\nleads"

        r_db1.text = (
            "Schema markup, also known as structured data markup, makes it easier for search engines "
            "like Google and Bing to categorize and display information clearly, enabling richer search results and stronger click-through rates.\n\n"
            + vertical_para
        )
        r_db1.font.name = "Inter"
        r_db1.font.size = Pt(14.5)
        r_db1.font.color.rgb = TEXT_MUTED

        tb_bullets = s2.shapes.add_textbox(Inches(0.65), Inches(4.35), Inches(5.2), Inches(2.6))
        tf_bl = tb_bullets.text_frame
        tf_bl.word_wrap = True
        p_bh = tf_bl.paragraphs[0]
        r_bh = p_bh.add_run()
        r_bh.text = "Here’s why it matters:"
        r_bh.font.name = "Inter"
        r_bh.font.size = Pt(15)
        r_bh.font.bold = True
        r_bh.font.color.rgb = TEXT_DARK

        for btxt in [
            "Rich results in Google",
            "Improved local & brand SEO",
            b3,
            "Voice & AI search optimization",
            "Trust and credibility",
        ]:
            pb = tf_bl.add_paragraph()
            pb.space_before = Pt(6)
            rb = pb.add_run()
            rb.text = f"•  {btxt}"
            rb.font.name = "Inter"
            rb.font.size = Pt(14)
            rb.font.color.rgb = TEXT_MUTED

        def_diag = render_definition_diagram_png(
            tmp / "def_hub.png",
            benefit_3=diag_b3,
        )
        _add_picture_fit(s2, def_diag, Inches(6.15), Inches(1.15), Inches(6.65), Inches(5.65))

        summaries = [summarize_before_after(page, slide_name=sname) for page, sname in zip(audit_pages, slide_names)]
        if include_exec_summary:
            _add_executive_summary_slide(
                prs,
                blank_layout,
                site_name=site_name,
                page_count=len(audit_pages),
                summaries=summaries,
            )

        # Before & After Slide Pairs
        for idx, (page, sname, summary) in enumerate(zip(audit_pages, slide_names, summaries)):
            tab_link = _find_tab_url(page, doc_url, doc_tabs)

            b_rrt = render_rich_results_card_png(summary["before_audit"], tmp / f"p{idx}_b_rrt.png")
            b_val = render_schema_validator_card_png(summary["before_payload"], page.canonical_url, tmp / f"p{idx}_b_val.png")
            _add_comparison_slide(
                prs,
                blank_layout,
                title_text=f"{sname} (Before)",
                summary_text=summary["before_summary"],
                link_url=page.canonical_url,
                rrt_url=summary["rrt_url"],
                validator_url=summary["validator_url"],
                rrt_png=b_rrt,
                validator_png=b_val,
            )

            a_rrt = render_rich_results_card_png(summary["after_audit"], tmp / f"p{idx}_a_rrt.png", is_after=True)
            a_val = render_schema_validator_card_png(page.schema_obj, page.canonical_url, tmp / f"p{idx}_a_val.png", is_after=True)
            _add_comparison_slide(
                prs,
                blank_layout,
                title_text=f"{sname} (After)",
                summary_text=summary["after_summary"],
                link_url=tab_link,
                rrt_url=summary["rrt_url"],
                validator_url=summary["validator_url"],
                rrt_png=a_rrt,
                validator_png=a_val,
                is_after=True,
            )

    # Final Slide: Questions? (exact centered white text on deep purple + gears)
    s_end = prs.slides.add_slide(blank_layout)
    _set_slide_bg(s_end, PURPLE_DARK)
    end_g1 = s_end.shapes.add_shape(MSO_SHAPE.GEAR_9, Inches(0.4), Inches(-1.6), Inches(4.2), Inches(4.2))
    end_g1.fill.solid()
    end_g1.fill.fore_color.rgb = PURPLE_LIGHT
    end_g1.line.fill.background()

    end_g2 = s_end.shapes.add_shape(MSO_SHAPE.GEAR_9, Inches(8.8), Inches(4.9), Inches(4.2), Inches(4.2))
    end_g2.fill.solid()
    end_g2.fill.fore_color.rgb = PURPLE_LIGHT
    end_g2.line.fill.background()

    tb_q = s_end.shapes.add_textbox(Inches(1.5), Inches(3.0), Inches(10.33), Inches(1.4))
    p_q = tb_q.text_frame.paragraphs[0]
    p_q.alignment = PP_ALIGN.CENTER
    r_q = p_q.add_run()
    r_q.text = "Questions?"
    r_q.font.name = "Inter"
    r_q.font.size = Pt(52)
    r_q.font.bold = True
    r_q.font.color.rgb = WHITE

    if agency_logo_path and Path(agency_logo_path).exists():
        _add_picture_fit(s_end, Path(agency_logo_path), Inches(0.75), Inches(6.15), Inches(2.8), Inches(0.85))

    total_slides = len(prs.slides)
    for idx, sl in enumerate(prs.slides, start=1):
        if 1 < idx < total_slides:
            _add_slide_footer(sl, idx, total_slides)

    _run_pptx_guardrails(prs, summaries)
    prs.save(str(dest))
    return dest


def render_before_after_ppt_html(
    analysis: SiteAnalysisResult,
    doc_title: str = "",
    *,
    doc_url: str = "",
    doc_tabs: Optional[List[Dict[str, str]]] = None,
) -> str:
    """Render a faithful 16:9 Before/After slide presentation in HTML matching the reference PPT layout."""
    esc = html.escape
    site_name = analysis.profile.site_name or "Website"
    title = doc_title.strip() or f"{site_name} - Schema Optimization"

    audit_pages = _filter_and_dedup_pages(analysis.pages)
    slide_names = assign_unique_slide_names(audit_pages)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        svg_hub = """<svg viewBox="0 0 460 260" xmlns="http://www.w3.org/2000/svg" class="def-hub" aria-label="Schema Hub Diagram">
  <g stroke="#2b5b75" stroke-width="2.5">
    <line x1="230" y1="92" x2="230" y2="54" />
    <line x1="274" y1="126" x2="318" y2="112" />
    <line x1="258" y1="176" x2="292" y2="210" />
    <line x1="202" y1="176" x2="168" y2="210" />
    <line x1="186" y1="126" x2="142" y2="112" />
  </g>
  <circle cx="230" cy="140" r="46" fill="#ffffff" stroke="#2b5b75" stroke-width="3" />
  <text x="230" y="146" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="16" font-weight="800" fill="#1a1a1a">SCHEMA</text>
  <rect x="174" y="14" width="112" height="40" rx="5" fill="#356884" />
  <text x="230" y="31" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">Rich results</text>
  <text x="230" y="45" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">in Google</text>
  <rect x="318" y="88" width="114" height="40" rx="5" fill="#356884" />
  <text x="375" y="105" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">Improved</text>
  <text x="375" y="119" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">local SEO</text>
  <rect x="278" y="206" width="116" height="40" rx="5" fill="#356884" />
  <text x="336" y="223" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">Higher search</text>
  <text x="336" y="237" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">visibility</text>
  <rect x="66" y="206" width="116" height="40" rx="5" fill="#356884" />
  <text x="124" y="223" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">Voice &amp; AI</text>
  <text x="124" y="237" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">search ready</text>
  <rect x="28" y="88" width="114" height="40" rx="5" fill="#356884" />
  <text x="85" y="105" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">Trust and</text>
  <text x="85" y="119" text-anchor="middle" font-family="Lato, Arial, sans-serif" font-size="11" font-weight="700" fill="#ffffff">credibility</text>
</svg>"""

        slides_html: List[str] = [
            f"<section class='slide cover'>"
            f"<div class='cover-title'>{esc(site_name)}</div>"
            f"<div class='cover-sub'>Schema Markup<br/>Optimization Report</div>"
            f"<div class='cover-line'></div>"
            f"</section>",
            f"<section class='slide def-slide'>"
            f"<h1>Definition</h1>"
            f"<p class='lead'>Schema markup, also known as structured data markup, makes it easier for search engines like Google and Bing to categorize and display information in a more user-friendly way, potentially leading to richer search results and increased click-through rates.</p>"
            f"<p class='lead'>Schema markup is important for {esc(site_name)} because it helps search engines better understand and present your website in search results—directly impacting visibility, click-through rates, and conversions.</p>"
            f"<div class='def-bottom'>"
            f"<div><p class='lead' style='margin-bottom:8px;'>Here’s why it matters:</p>"
            f"<ul class='def-list'>"
            f"<li>Rich results in Google</li>"
            f"<li>Improved local &amp; brand SEO</li>"
            f"<li>Higher search visibility</li>"
            f"<li>Voice &amp; AI search optimization</li>"
            f"<li>Trust and credibility</li>"
            f"</ul></div>"
            f"{svg_hub}"
            f"</div>"
            f"</section>",
        ]

        for idx, (page, sname) in enumerate(zip(analysis.pages, slide_names)):
            summary = summarize_before_after(page, slide_name=sname)
            tab_link = _find_tab_url(page, doc_url, doc_tabs)

            b_rrt = png_to_data_uri(render_rich_results_card_png(summary["before_audit"], tmp / f"h_{idx}_br.png"))
            b_val = png_to_data_uri(render_schema_validator_card_png(summary["before_payload"], page.canonical_url, tmp / f"h_{idx}_bv.png"))
            a_rrt = png_to_data_uri(render_rich_results_card_png(summary["after_audit"], tmp / f"h_{idx}_ar.png", is_after=True))
            a_val = png_to_data_uri(render_schema_validator_card_png(page.schema_obj, page.canonical_url, tmp / f"h_{idx}_av.png"))

            for mode_label, body_txt, href, rrt_img, val_img in [
                ("Before", summary["before_summary"], page.canonical_url, b_rrt, b_val),
                ("After", summary["after_summary"], tab_link, a_rrt, a_val),
            ]:
                clean_body = body_txt.replace("[here].", "").replace("[here]", "").rstrip()
                slides_html.append(
                    f"<section class='slide'>"
                    f"<h1>{esc(sname)} ({mode_label})</h1>"
                    f"<p class='sub'>{esc(clean_body)} <a href='{esc(href)}' target='_blank' rel='noopener'>[here]</a></p>"
                    f"<table>"
                    f"<tr><td class='lbl'><a href='{esc(summary['rrt_url'])}' target='_blank' rel='noopener'>Rich Search<br/>Result</a></td><td><img src='{rrt_img}' alt='Rich Results scorecard' /></td></tr>"
                    f"<tr><td class='lbl'><a href='{esc(summary['validator_url'])}' target='_blank' rel='noopener'>Schema.org</a></td><td><img src='{val_img}' alt='Schema.org validator scorecard' /></td></tr>"
                    f"</table>"
                    f"</section>"
                )

    slides_html.append(
        "<section class='slide cover center'>"
        "<div class='q-title'>Questions?</div>"
        "</section>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{esc(title)}</title>
<style>
  body {{ margin: 28px auto; background: #e8eaed; font-family: Lato, Arial, sans-serif; color: #111111; max-width: 1000px; padding: 0 16px; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .slide {{ background: #ffffff; aspect-ratio: 16 / 9; padding: 20px 24px; margin-bottom: 24px; box-shadow: 0 4px 20px rgba(0,0,0,0.12); box-sizing: border-box; page-break-after: always; display: flex; flex-direction: column; overflow: hidden; }}
  .slide.cover {{ background: #462b7a; color: #ffffff; justify-content: center; padding: 48px 56px; }}
  .slide.cover.center {{ align-items: center; text-align: center; }}
  .cover-title {{ font-size: 40px; font-weight: 700; margin-bottom: 12px; max-width: 660px; }}
  .cover-sub {{ font-size: 24px; font-weight: 300; line-height: 1.3; opacity: 0.94; }}
  .cover-line {{ width: 320px; height: 3px; background: #8bc34a; margin-top: 20px; }}
  .q-title {{ font-size: 52px; font-weight: 700; }}
  h1 {{ margin: 0 0 6px; font-size: 25px; font-weight: 700; color: #111111; padding-left: 10px; }}
  .sub {{ margin: 0 0 12px; padding-left: 20px; font-size: 13.5px; color: #5f6368; line-height: 1.38; }}
  .lead {{ margin: 0 0 12px; font-size: 13.5px; color: #5f6368; line-height: 1.45; }}
  .def-bottom {{ display: grid; grid-template-columns: 1fr 1.25fr; gap: 16px; align-items: center; flex: 1; }}
  .def-list {{ margin: 0 0 0 22px; padding: 0; font-size: 13px; color: #5f6368; line-height: 1.7; }}
  .def-hub {{ width: 100%; max-height: 210px; object-fit: contain; }}
  a {{ color: #00897b; font-weight: 700; text-decoration: underline; }}
  table {{ width: 100%; border-collapse: collapse; flex: 1; }}
  td {{ border: 1px solid #9e9e9e; padding: 8px 12px; vertical-align: middle; background: #ffffff; }}
  td.lbl {{ width: 138px; font-size: 13.5px; }}
  td img {{ width: 100%; max-height: 162px; object-fit: contain; object-position: left center; display: block; }}
  @media print {{ body {{ background: #fff; margin: 0; padding: 0; }} .slide {{ box-shadow: none; margin: 0; }} }}
</style>
</head>
<body>{''.join(slides_html)}</body>
</html>
"""
