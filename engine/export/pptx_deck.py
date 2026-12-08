"""Before/After Schema Optimization PPTX & Widescreen HTML Deck exporter matching the reference PPT template."""

from __future__ import annotations

import html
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
    render_rich_results_card_png,
    render_schema_validator_card_png,
    summarize_before_after,
)

# Exact widescreen 16:9 slide geometry matching reference deck (9144000 x 5143500 EMU = 10" x 5.625")
SLIDE_W = Inches(10.0)
SLIDE_H = Inches(5.625)

PURPLE_DARK = RGBColor(0x46, 0x2B, 0x7A)
PURPLE_LIGHT = RGBColor(0x7E, 0x67, 0xAC)
GREEN_ACCENT = RGBColor(0x8B, 0xC3, 0x4A)
TEAL_LINK = RGBColor(0x00, 0x79, 0x6B)
TEXT_DARK = RGBColor(0x1A, 0x1A, 0x1A)
TEXT_MUTED = RGBColor(0x4A, 0x55, 0x68)
BORDER_GRAY = RGBColor(0xD0, 0xD7, 0xDE)
ROW_LABEL_BG = RGBColor(0xF8, 0xFA, 0xFC)
BEFORE_BG = RGBColor(0xFE, 0xF2, 0xF2)
BEFORE_FG = RGBColor(0xB4, 0x23, 0x18)
AFTER_BG = RGBColor(0xEC, 0xFD, 0xF3)
AFTER_FG = RGBColor(0x06, 0x76, 0x47)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _set_slide_bg(slide: Any, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _set_cell_border(cell: Any, color_hex: str = "D0D7DE", width_emu: str = "12700") -> None:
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


def _set_cell_fill(cell: Any, color: RGBColor) -> None:
    cell.fill.solid()
    cell.fill.fore_color.rgb = color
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


def _add_comparison_slide(
    prs: Any,
    blank_layout: Any,
    *,
    phase_label: str,
    title_text: str,
    page_url: str,
    summary_text: str,
    link_url: str,
    rrt_url: str,
    validator_url: str,
    rrt_png: Path,
    validator_png: Path,
) -> None:
    slide = prs.slides.add_slide(blank_layout)
    _set_slide_bg(slide, WHITE)

    # Top accent hairline
    top_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), SLIDE_W, Inches(0.05))
    top_bar.fill.solid()
    top_bar.fill.fore_color.rgb = AFTER_FG if phase_label == "AFTER" else PURPLE_DARK
    top_bar.line.fill.background()

    # Slide Heading
    tb_title = slide.shapes.add_textbox(Inches(0.36), Inches(0.16), Inches(7.7), Inches(0.42))
    tf_t = tb_title.text_frame
    tf_t.word_wrap = True
    p_t = tf_t.paragraphs[0]
    r_t = p_t.add_run()
    r_t.text = title_text
    r_t.font.name = "Lato"
    r_t.font.size = Pt(21)
    r_t.font.bold = True
    r_t.font.color.rgb = TEXT_DARK

    # Phase status pill (top-right)
    pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.25), Inches(0.18), Inches(1.45), Inches(0.32))
    pill.fill.solid()
    pill.fill.fore_color.rgb = AFTER_BG if phase_label == "AFTER" else BEFORE_BG
    pill.line.color.rgb = AFTER_FG if phase_label == "AFTER" else BEFORE_FG
    pill.line.width = Pt(1)
    p_pill = pill.text_frame.paragraphs[0]
    p_pill.alignment = PP_ALIGN.CENTER
    rp = p_pill.add_run()
    rp.text = "AFTER · V30.1" if phase_label == "AFTER" else "BEFORE · LIVE"
    rp.font.name = "Lato"
    rp.font.size = Pt(10)
    rp.font.bold = True
    rp.font.color.rgb = AFTER_FG if phase_label == "AFTER" else BEFORE_FG

    # Subtitle with URL + clickable [here] link
    tb_sub = slide.shapes.add_textbox(Inches(0.36), Inches(0.60), Inches(9.32), Inches(0.68))
    tf_s = tb_sub.text_frame
    tf_s.word_wrap = True
    p_s = tf_s.paragraphs[0]
    p_s.line_spacing = 1.18
    body_prefix = summary_text.replace("[here].", "").replace("[here]", "").rstrip()
    r_body = p_s.add_run()
    r_body.text = body_prefix + " "
    r_body.font.name = "Lato"
    r_body.font.size = Pt(11.5)
    r_body.font.color.rgb = TEXT_MUTED

    r_link = p_s.add_run()
    r_link.text = "[here]"
    r_link.font.name = "Lato"
    r_link.font.size = Pt(11.5)
    r_link.font.bold = True
    r_link.font.color.rgb = TEAL_LINK
    r_link.font.underline = True
    r_link.hyperlink.address = link_url

    # 2x2 Comparison Table
    table_shape = slide.shapes.add_table(2, 2, Inches(0.28), Inches(1.34), Inches(9.44), Inches(4.02))
    tbl = table_shape.table
    tbl.columns[0].width = Inches(1.52)
    tbl.columns[1].width = Inches(7.92)
    tbl.rows[0].height = Inches(2.01)
    tbl.rows[1].height = Inches(2.01)

    row_specs = [
        (0, "Rich Search\nResult", rrt_url, rrt_png),
        (1, "Schema.org", validator_url, validator_png),
    ]
    for r_idx, label, url_target, png_path in row_specs:
        c0 = tbl.cell(r_idx, 0)
        c1 = tbl.cell(r_idx, 1)
        _set_cell_fill(c0, ROW_LABEL_BG)
        _set_cell_fill(c1, WHITE)
        _set_cell_border(c0)
        _set_cell_border(c1)

        p0 = c0.text_frame.paragraphs[0]
        p0.alignment = PP_ALIGN.LEFT
        run0 = p0.add_run()
        run0.text = label
        run0.font.name = "Lato"
        run0.font.size = Pt(13)
        run0.font.bold = True
        run0.font.color.rgb = TEAL_LINK
        run0.font.underline = True
        run0.hyperlink.address = url_target

        c1.text = ""
        row_top = Inches(1.34 + r_idx * 2.01 + 0.08)
        _add_picture_fit(slide, png_path, Inches(1.90), row_top, Inches(7.68), Inches(1.85))


def export_before_after_pptx(
    analysis: SiteAnalysisResult,
    out_path: Union[str, Path],
    *,
    doc_url: str = "",
    doc_tabs: Optional[List[Dict[str, str]]] = None,
) -> Path:
    """Export a widescreen Before/After Schema Optimization .pptx presentation matching the reference PPT template."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    blank_layout = prs.slide_layouts[6]

    p = analysis.profile
    site_name = p.site_name or "Website"

    # Slide 1: Cover
    s1 = prs.slides.add_slide(blank_layout)
    _set_slide_bg(s1, PURPLE_DARK)
    deco = s1.shapes.add_shape(MSO_SHAPE.GEAR_9, Inches(6.6), Inches(0.35), Inches(4.4), Inches(4.4))
    deco.fill.solid()
    deco.fill.fore_color.rgb = PURPLE_LIGHT
    deco.line.fill.background()

    tb_cov = s1.shapes.add_textbox(Inches(0.65), Inches(1.45), Inches(6.1), Inches(2.2))
    tf_c = tb_cov.text_frame
    tf_c.word_wrap = True
    p_c1 = tf_c.paragraphs[0]
    r_c1 = p_c1.add_run()
    r_c1.text = site_name[:68]
    r_c1.font.name = "Lato"
    r_c1.font.size = Pt(34 if len(site_name) < 34 else 28)
    r_c1.font.bold = True
    r_c1.font.color.rgb = WHITE

    p_c2 = tf_c.add_paragraph()
    p_c2.space_before = Pt(12)
    r_c2 = p_c2.add_run()
    r_c2.text = f"Schema Markup Optimization ({p.entity_type})\nSchemaCraft AI · V30.1 + Google Rich Results"
    r_c2.font.name = "Lato"
    r_c2.font.size = Pt(18)
    r_c2.font.color.rgb = WHITE

    line_acc = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(3.85), Inches(3.6), Inches(0.05))
    line_acc.fill.solid()
    line_acc.fill.fore_color.rgb = GREEN_ACCENT
    line_acc.line.fill.background()

    # Slide 2: Definition
    s2 = prs.slides.add_slide(blank_layout)
    _set_slide_bg(s2, WHITE)
    tb_def_t = s2.shapes.add_textbox(Inches(0.55), Inches(0.32), Inches(8.8), Inches(0.6))
    p_dt = tb_def_t.text_frame.paragraphs[0]
    r_dt = p_dt.add_run()
    r_dt.text = "Definition"
    r_dt.font.name = "Lato"
    r_dt.font.size = Pt(28)
    r_dt.font.bold = True
    r_dt.font.color.rgb = TEXT_DARK

    tb_def_b = s2.shapes.add_textbox(Inches(0.55), Inches(1.05), Inches(8.8), Inches(3.8))
    tf_db = tb_def_b.text_frame
    tf_db.word_wrap = True
    p_db1 = tf_db.paragraphs[0]
    p_db1.line_spacing = 1.25
    r_db1 = p_db1.add_run()
    r_db1.text = (
        f"Schema markup structures {site_name}'s {p.entity_type} catalog and content into linked "
        "Schema.org @graph entities so Google Search, Rich Results, and AI assistants accurately understand every page.\n\nWhy this matters:"
    )
    r_db1.font.name = "Lato"
    r_db1.font.size = Pt(14)
    r_db1.font.color.rgb = TEXT_DARK

    for bullet in [
        "Rich Results eligibility in Google Search (Breadcrumbs, Merchant Listings, Organization, Reviews)",
        "Connected entity graph linking WebSite, Organization, Store/LocalBusiness, and page entities",
        "Zero-fabrication schema built strictly from verified HTML signals",
        "Machine-readable clarity for Google Search, AI Overviews, and voice search",
        f"Audited {len(analysis.pages)} pages · {analysis.total_nodes} @graph nodes · {analysis.average_score}/100 avg score",
    ]:
        pb = tf_db.add_paragraph()
        pb.space_before = Pt(7)
        rb = pb.add_run()
        rb.text = f"•  {bullet}"
        rb.font.name = "Lato"
        rb.font.size = Pt(13)
        rb.font.color.rgb = PURPLE_DARK

    # Unique slide names (never repeat 'Product Page' 10x)
    slide_names = assign_unique_slide_names(analysis.pages)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, (page, sname) in enumerate(zip(analysis.pages, slide_names)):
            summary = summarize_before_after(page, slide_name=sname)
            tab_link = _find_tab_url(page, doc_url, doc_tabs)

            before_rrt_png = render_rich_results_card_png(summary["before_audit"], tmp / f"p{idx}_b_rrt.png")
            before_val_png = render_schema_validator_card_png(
                summary["before_payload"],
                page.canonical_url,
                tmp / f"p{idx}_b_val.png",
            )
            _add_comparison_slide(
                prs,
                blank_layout,
                phase_label="BEFORE",
                title_text=f"{sname} (Before)",
                page_url=page.canonical_url,
                summary_text=summary["before_summary"],
                link_url=page.canonical_url,
                rrt_url=summary["rrt_url"],
                validator_url=summary["validator_url"],
                rrt_png=before_rrt_png,
                validator_png=before_val_png,
            )

            after_rrt_png = render_rich_results_card_png(summary["after_audit"], tmp / f"p{idx}_a_rrt.png")
            after_val_png = render_schema_validator_card_png(
                page.schema_obj,
                page.canonical_url,
                tmp / f"p{idx}_a_val.png",
            )
            _add_comparison_slide(
                prs,
                blank_layout,
                phase_label="AFTER",
                title_text=f"{sname} (After)",
                page_url=page.canonical_url,
                summary_text=summary["after_summary"],
                link_url=tab_link,
                rrt_url=summary["rrt_url"],
                validator_url=summary["validator_url"],
                rrt_png=after_rrt_png,
                validator_png=after_val_png,
            )

    # Final Slide: Questions?
    s_end = prs.slides.add_slide(blank_layout)
    _set_slide_bg(s_end, PURPLE_DARK)
    tb_q = s_end.shapes.add_textbox(Inches(0.8), Inches(1.8), Inches(8.4), Inches(2.0))
    tf_q = tb_q.text_frame
    tf_q.word_wrap = True
    p_q1 = tf_q.paragraphs[0]
    r_q1 = p_q1.add_run()
    r_q1.text = "Questions?"
    r_q1.font.name = "Lato"
    r_q1.font.size = Pt(42)
    r_q1.font.bold = True
    r_q1.font.color.rgb = WHITE

    p_q2 = tf_q.add_paragraph()
    p_q2.space_before = Pt(14)
    r_q2 = p_q2.add_run()
    r_q2.text = f"{site_name} ({p.entity_type}) · {len(analysis.pages)} Pages Audited · {analysis.total_nodes} @graph Nodes · {analysis.average_score}/100 Avg Score"
    r_q2.font.name = "Lato"
    r_q2.font.size = Pt(14)
    r_q2.font.color.rgb = GREEN_ACCENT

    prs.save(str(dest))
    return dest


def render_before_after_ppt_html(
    analysis: SiteAnalysisResult,
    doc_title: str = "",
    *,
    doc_url: str = "",
    doc_tabs: Optional[List[Dict[str, str]]] = None,
) -> str:
    """Render a polished 16:9 Before/After slide presentation in HTML with high-DPI scorecard PNGs."""
    esc = html.escape
    site_name = analysis.profile.site_name or "Website"
    etype = analysis.profile.entity_type or "LocalBusiness"
    title = doc_title.strip() or f"{site_name} - Schema Optimization PPT"

    slides_html: List[str] = [
        f"<section class='slide cover'>"
        f"<div class='cover-badge'>{esc(etype)} · Schema.org V30.1 + Rich Results</div>"
        f"<div class='cover-title'>{esc(site_name)}</div>"
        f"<div class='cover-sub'>Schema Markup Optimization Deck</div>"
        f"<div class='cover-line'></div>"
        f"</section>",
        f"<section class='slide'>"
        f"<h1>Definition</h1>"
        f"<p class='lead'>Schema markup structures {esc(site_name)}'s {esc(etype)} entities for Google Search, Rich Results, and AI answer engines.</p>"
        f"<ul class='def-list'>"
        f"<li><strong>Rich Search Results:</strong> Unlocks Breadcrumbs, Organization, Merchant Product &amp; Review rich snippets</li>"
        f"<li><strong>Unified @graph Architecture:</strong> Connects {analysis.total_nodes} entities across {len(analysis.pages)} audited pages via stable @id URIs</li>"
        f"<li><strong>Zero-Fabrication Quality:</strong> Average validation score {analysis.average_score}/100 against official Google Search Central rules</li>"
        f"</ul>"
        f"</section>",
    ]

    slide_names = assign_unique_slide_names(analysis.pages)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, (page, sname) in enumerate(zip(analysis.pages, slide_names)):
            summary = summarize_before_after(page, slide_name=sname)
            tab_link = _find_tab_url(page, doc_url, doc_tabs)

            b_rrt = png_to_data_uri(render_rich_results_card_png(summary["before_audit"], tmp / f"h_{idx}_br.png"))
            b_val = png_to_data_uri(render_schema_validator_card_png(summary["before_payload"], page.canonical_url, tmp / f"h_{idx}_bv.png"))
            a_rrt = png_to_data_uri(render_rich_results_card_png(summary["after_audit"], tmp / f"h_{idx}_ar.png"))
            a_val = png_to_data_uri(render_schema_validator_card_png(page.schema_obj, page.canonical_url, tmp / f"h_{idx}_av.png"))

            for mode_label, badge_cls, body_txt, href, rrt_img, val_img in [
                ("Before", "badge-before", summary["before_summary"], page.canonical_url, b_rrt, b_val),
                ("After", "badge-after", summary["after_summary"], tab_link, a_rrt, a_val),
            ]:
                clean_body = body_txt.replace("[here].", "").replace("[here]", "").rstrip()
                badge_txt = "BEFORE · LIVE" if mode_label == "Before" else "AFTER · V30.1"
                slides_html.append(
                    f"<section class='slide'>"
                    f"<div class='slide-head'>"
                    f"<div><h1>{esc(sname)} ({mode_label})</h1><div class='url-chip'>{esc(page.canonical_url)}</div></div>"
                    f"<span class='phase-badge {badge_cls}'>{badge_txt}</span>"
                    f"</div>"
                    f"<p class='sub'>{esc(clean_body)} <a href='{esc(href)}' target='_blank' rel='noopener'>[here]</a></p>"
                    f"<table>"
                    f"<tr><td class='lbl'><a href='{esc(summary['rrt_url'])}' target='_blank' rel='noopener'>Rich Search<br/>Result ↗</a></td><td><img src='{rrt_img}' alt='Rich Results scorecard' /></td></tr>"
                    f"<tr><td class='lbl'><a href='{esc(summary['validator_url'])}' target='_blank' rel='noopener'>Schema.org ↗</a></td><td><img src='{val_img}' alt='Schema.org validator scorecard' /></td></tr>"
                    f"</table>"
                    f"</section>"
                )

    slides_html.append(
        f"<section class='slide cover'>"
        f"<div class='cover-title'>Questions?</div>"
        f"<div class='cover-sub'>{esc(site_name)} ({esc(etype)}) · {len(analysis.pages)} Pages Audited · {analysis.total_nodes} @graph Nodes · {analysis.average_score}/100 Avg Score</div>"
        f"</section>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{esc(title)}</title>
<style>
  body {{ margin: 28px auto; background: #eef1f6; font-family: Lato, -apple-system, BlinkMacSystemFont, sans-serif; color: #1a1a1a; max-width: 1040px; padding: 0 16px; }}
  .slide {{ background: #ffffff; aspect-ratio: 16 / 9; padding: 26px 34px; margin-bottom: 26px; border-radius: 10px; box-shadow: 0 8px 28px rgba(15, 23, 42, 0.10); box-sizing: border-box; page-break-after: always; display: flex; flex-direction: column; border-top: 5px solid #462b7a; }}
  .slide.cover {{ background: linear-gradient(135deg, #3c216d 0%, #52338d 100%); color: #ffffff; justify-content: center; border-top: 0; }}
  .cover-badge {{ display: inline-block; align-self: flex-start; font-size: 12px; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.28); padding: 5px 12px; border-radius: 999px; margin-bottom: 16px; }}
  .cover-title {{ font-size: 40px; font-weight: 800; line-height: 1.15; margin-bottom: 10px; max-width: 780px; }}
  .cover-sub {{ font-size: 19px; opacity: 0.92; }}
  .cover-line {{ width: 320px; height: 4px; background: #8bc34a; margin-top: 22px; border-radius: 2px; }}
  .slide-head {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 6px; }}
  h1 {{ margin: 0; font-size: 24px; font-weight: 800; color: #111827; }}
  .url-chip {{ font-size: 11.5px; color: #64748b; margin-top: 2px; font-family: ui-monospace, SFMono-Regular, monospace; }}
  .phase-badge {{ font-size: 11px; font-weight: 800; padding: 4px 12px; border-radius: 999px; white-space: nowrap; letter-spacing: 0.04em; }}
  .badge-before {{ background: #fef2f2; color: #b42318; border: 1px solid #fecdca; }}
  .badge-after {{ background: #ecfdf3; color: #067647; border: 1px solid #abefc6; }}
  .lead {{ font-size: 16px; color: #334155; margin: 14px 0; line-height: 1.5; }}
  .def-list {{ margin: 8px 0 0 18px; padding: 0; font-size: 14.5px; line-height: 1.75; color: #1e293b; }}
  .sub {{ margin: 2px 0 12px; font-size: 13px; color: #475569; line-height: 1.45; }}
  a {{ color: #00796b; font-weight: 700; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  table {{ width: 100%; border-collapse: collapse; flex: 1; }}
  td {{ border: 1px solid #d0d7de; padding: 8px 12px; vertical-align: middle; background: #ffffff; }}
  td.lbl {{ width: 145px; font-size: 14px; background: #f8fafc; }}
  td img {{ width: 100%; max-height: 165px; object-fit: contain; object-position: left center; display: block; image-rendering: -webkit-optimize-contrast; }}
  @media print {{ body {{ background: #fff; margin: 0; padding: 0; }} .slide {{ box-shadow: none; margin: 0; border-radius: 0; }} }}
</style>
</head>
<body>{''.join(slides_html)}</body>
</html>
"""
