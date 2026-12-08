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
    png_to_data_uri,
    render_rich_results_card_png,
    render_schema_validator_card_png,
    summarize_before_after,
)

# Exact slide dimensions from reference presentation (9144000 x 5143500 EMU = 10" x 5.625" 16:9)
SLIDE_W = Inches(10.0)
SLIDE_H = Inches(5.625)

PURPLE_DARK = RGBColor(0x46, 0x2B, 0x7A)
PURPLE_LIGHT = RGBColor(0x8D, 0x7B, 0xB3)
GREEN_ACCENT = RGBColor(0x8B, 0xC3, 0x4A)
TEAL_LINK = RGBColor(0x00, 0x89, 0x7B)
TEXT_DARK = RGBColor(0x1A, 0x1A, 0x1A)
TEXT_MUTED = RGBColor(0x5F, 0x63, 0x68)
BORDER_GRAY = RGBColor(0x9E, 0x9E, 0x9E)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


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
) -> None:
    slide = prs.slides.add_slide(blank_layout)
    _set_slide_bg(slide, WHITE)

    # Slide Heading
    tb_title = slide.shapes.add_textbox(Inches(0.38), Inches(0.18), Inches(9.2), Inches(0.45))
    tf_t = tb_title.text_frame
    tf_t.word_wrap = True
    p_t = tf_t.paragraphs[0]
    r_t = p_t.add_run()
    r_t.text = title_text
    r_t.font.name = "Lato"
    r_t.font.size = Pt(24)
    r_t.font.bold = True
    r_t.font.color.rgb = TEXT_DARK

    # Subtitle with trailing clickable [here] link
    tb_sub = slide.shapes.add_textbox(Inches(0.48), Inches(0.66), Inches(9.1), Inches(0.68))
    tf_s = tb_sub.text_frame
    tf_s.word_wrap = True
    p_s = tf_s.paragraphs[0]
    p_s.line_spacing = 1.15
    body_prefix = summary_text.replace("[here].", "").replace("[here]", "").rstrip()
    r_body = p_s.add_run()
    r_body.text = body_prefix + " "
    r_body.font.name = "Lato"
    r_body.font.size = Pt(12.5)
    r_body.font.color.rgb = TEXT_MUTED

    r_link = p_s.add_run()
    r_link.text = "[here]"
    r_link.font.name = "Lato"
    r_link.font.size = Pt(12.5)
    r_link.font.color.rgb = TEAL_LINK
    r_link.font.underline = True
    r_link.hyperlink.address = link_url

    # Subtle corner brand accent matching template slide footer
    accent_bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.45), Inches(5.38), Inches(0.55), Inches(0.1))
    accent_bar.fill.solid()
    accent_bar.fill.fore_color.rgb = GREEN_ACCENT
    accent_bar.line.fill.background()

    # 2x2 Comparison Table
    table_shape = slide.shapes.add_table(2, 2, Inches(0.22), Inches(1.42), Inches(9.56), Inches(3.86))
    tbl = table_shape.table
    tbl.columns[0].width = Inches(1.45)
    tbl.columns[1].width = Inches(8.11)
    tbl.rows[0].height = Inches(1.93)
    tbl.rows[1].height = Inches(1.93)

    row_specs = [
        (0, "Rich Search\nResult", rrt_url, rrt_png),
        (1, "Schema.org", validator_url, validator_png),
    ]
    for r_idx, label, url_target, png_path in row_specs:
        c0 = tbl.cell(r_idx, 0)
        c1 = tbl.cell(r_idx, 1)
        _set_cell_white(c0)
        _set_cell_white(c1)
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

        # Keep cell 1 clean and overlay crisp PNG card inside cell bounds
        c1.text = ""
        row_top = Inches(1.42 + r_idx * 1.93 + 0.08)
        _add_picture_fit(slide, png_path, Inches(1.80), row_top, Inches(7.82), Inches(1.76))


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
    deco = s1.shapes.add_shape(MSO_SHAPE.GEAR_9, Inches(6.6), Inches(0.3), Inches(4.5), Inches(4.5))
    deco.fill.solid()
    deco.fill.fore_color.rgb = PURPLE_LIGHT
    deco.line.fill.background()

    tb_cov = s1.shapes.add_textbox(Inches(0.65), Inches(1.65), Inches(6.2), Inches(2.0))
    tf_c = tb_cov.text_frame
    tf_c.word_wrap = True
    p_c1 = tf_c.paragraphs[0]
    r_c1 = p_c1.add_run()
    r_c1.text = site_name
    r_c1.font.name = "Lato"
    r_c1.font.size = Pt(38)
    r_c1.font.bold = True
    r_c1.font.color.rgb = WHITE

    p_c2 = tf_c.add_paragraph()
    p_c2.space_before = Pt(10)
    r_c2 = p_c2.add_run()
    r_c2.text = "Schema Markup Optimization\nSchemaCraft AI · V30.1 + Rich Results"
    r_c2.font.name = "Lato"
    r_c2.font.size = Pt(20)
    r_c2.font.color.rgb = WHITE

    line_acc = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(3.82), Inches(3.4), Inches(0.04))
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
        f"Schema markup (structured data) helps search engines categorize {site_name}'s pages, "
        "unlock Rich Search Results, connect entity relationships via @graph @id references, "
        "and drive qualified organic traffic.\n\nWhy this matters:"
    )
    r_db1.font.name = "Lato"
    r_db1.font.size = Pt(14)
    r_db1.font.color.rgb = TEXT_DARK

    for bullet in [
        "Rich results eligibility in Google Search",
        "Stronger local SEO & Knowledge Panel entity linking",
        "Clearer service, product, room, and event discovery",
        "Voice search and AI answer engine precision",
        f"Audited {len(analysis.pages)} pages · Avg validation score {analysis.average_score}/100",
    ]:
        pb = tf_db.add_paragraph()
        pb.space_before = Pt(6)
        rb = pb.add_run()
        rb.text = f"•  {bullet}"
        rb.font.name = "Lato"
        rb.font.size = Pt(13.5)
        rb.font.color.rgb = PURPLE_DARK

    # Before & After Slide Pairs for every crawled page
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, page in enumerate(analysis.pages):
            summary = summarize_before_after(page)
            base_name = summary["slide_base_name"]
            tab_link = _find_tab_url(page, doc_url, doc_tabs)

            before_rrt_png = render_rich_results_card_png(summary["before_audit"], tmp / f"p{idx}_b_rrt.png")
            before_val_png = render_schema_validator_card_png(
                summary["before_payload"],
                page.canonical_url,
                tmp / f"p{idx}_b_val.png",
                errors=int(summary["before_audit"].get("error_count", 0)),
                warnings=int(summary["before_audit"].get("warning_count", 0)),
            )
            _add_comparison_slide(
                prs,
                blank_layout,
                title_text=f"{base_name} (Before)",
                summary_text=summary["before_summary"],
                link_url=page.canonical_url,
                rrt_url=summary["rrt_url"],
                validator_url=summary["validator_url"],
                rrt_png=before_rrt_png,
                validator_png=before_val_png,
            )

            after_err = sum(1 for c in page.checks if not c.passed and c.severity == "error")
            after_warn = sum(1 for c in page.checks if not c.passed and c.severity != "error")
            after_rrt_png = render_rich_results_card_png(summary["after_audit"], tmp / f"p{idx}_a_rrt.png")
            after_val_png = render_schema_validator_card_png(
                page.schema_obj,
                page.canonical_url,
                tmp / f"p{idx}_a_val.png",
                errors=after_err,
                warnings=after_warn,
            )
            _add_comparison_slide(
                prs,
                blank_layout,
                title_text=f"{base_name} (After)",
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
    tb_q = s_end.shapes.add_textbox(Inches(0.8), Inches(1.9), Inches(8.4), Inches(1.8))
    tf_q = tb_q.text_frame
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
    r_q2.text = f"{site_name} · {len(analysis.pages)} Pages Audited · {analysis.total_nodes} @graph Nodes · {analysis.average_score}/100 Avg Score"
    r_q2.font.name = "Lato"
    r_q2.font.size = Pt(15)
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
    """Render an interactive 16:9 Before/After slide presentation in HTML with embedded scorecard PNGs."""
    esc = html.escape
    site_name = analysis.profile.site_name or "Website"
    title = doc_title.strip() or f"{site_name} - Schema Optimization PPT"
    slides_html: List[str] = [
        f"<section class='slide cover'>"
        f"<div class='cover-title'>{esc(site_name)}</div>"
        f"<div class='cover-sub'>Schema Markup Optimization · Schema.org V30.1 &amp; Rich Results</div>"
        f"<div class='cover-line'></div>"
        f"</section>",
        f"<section class='slide'>"
        f"<h1>Definition</h1>"
        f"<p class='lead'>Schema markup structures {esc(site_name)}'s content into linked @graph entities for Google Rich Results and AI search.</p>"
        f"<ul>"
        f"<li>Rich results eligibility across Search Gallery categories</li>"
        f"<li>Canonical @id entity linking across {len(analysis.pages)} pages ({analysis.total_nodes} nodes)</li>"
        f"<li>Zero-fabrication compliance — average validation score {analysis.average_score}/100</li>"
        f"</ul>"
        f"</section>",
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, page in enumerate(analysis.pages):
            summary = summarize_before_after(page)
            base_name = summary["slide_base_name"]
            tab_link = _find_tab_url(page, doc_url, doc_tabs)

            b_rrt = png_to_data_uri(render_rich_results_card_png(summary["before_audit"], tmp / f"h_{idx}_br.png"))
            b_val = png_to_data_uri(render_schema_validator_card_png(summary["before_payload"], page.canonical_url, tmp / f"h_{idx}_bv.png"))
            a_err = sum(1 for c in page.checks if not c.passed and c.severity == "error")
            a_warn = sum(1 for c in page.checks if not c.passed and c.severity != "error")
            a_rrt = png_to_data_uri(render_rich_results_card_png(summary["after_audit"], tmp / f"h_{idx}_ar.png"))
            a_val = png_to_data_uri(render_schema_validator_card_png(page.schema_obj, page.canonical_url, tmp / f"h_{idx}_av.png", errors=a_err, warnings=a_warn))

            for mode_label, body_txt, href, rrt_img, val_img in [
                ("Before", summary["before_summary"], page.canonical_url, b_rrt, b_val),
                ("After", summary["after_summary"], tab_link, a_rrt, a_val),
            ]:
                clean_body = body_txt.replace("[here].", "").replace("[here]", "").rstrip()
                slides_html.append(
                    f"<section class='slide'>"
                    f"<h1>{esc(base_name)} ({mode_label})</h1>"
                    f"<p class='sub'>{esc(clean_body)} <a href='{esc(href)}' target='_blank' rel='noopener'>[here]</a></p>"
                    f"<table>"
                    f"<tr><td class='lbl'><a href='{esc(summary['rrt_url'])}' target='_blank' rel='noopener'>Rich Search<br/>Result</a></td><td><img src='{rrt_img}' alt='Rich Results scorecard' /></td></tr>"
                    f"<tr><td class='lbl'><a href='{esc(summary['validator_url'])}' target='_blank' rel='noopener'>Schema.org</a></td><td><img src='{val_img}' alt='Schema.org validator scorecard' /></td></tr>"
                    f"</table>"
                    f"</section>"
                )

    slides_html.append(
        f"<section class='slide cover'>"
        f"<div class='cover-title'>Questions?</div>"
        f"<div class='cover-sub'>{esc(site_name)} · {len(analysis.pages)} Pages · {analysis.total_nodes} @graph Nodes</div>"
        f"</section>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{esc(title)}</title>
<style>
  body {{ margin: 24px auto; background: #e9ecf1; font-family: Lato, Arial, sans-serif; color: #1a1a1a; max-width: 1000px; }}
  .slide {{ background: #ffffff; aspect-ratio: 16 / 9; padding: 28px 36px; margin-bottom: 24px; box-shadow: 0 6px 24px rgba(0,0,0,0.12); box-sizing: border-box; page-break-after: always; display: flex; flex-direction: column; }}
  .slide.cover {{ background: #462b7a; color: #ffffff; justify-content: center; }}
  .cover-title {{ font-size: 44px; font-weight: 700; margin-bottom: 12px; }}
  .cover-sub {{ font-size: 20px; opacity: 0.92; }}
  .cover-line {{ width: 320px; height: 4px; background: #8bc34a; margin-top: 20px; }}
  h1 {{ margin: 0 0 8px; font-size: 26px; font-weight: 700; }}
  .sub {{ margin: 0 0 14px; font-size: 13.5px; color: #5f6368; line-height: 1.4; }}
  a {{ color: #00897b; font-weight: 700; }}
  table {{ width: 100%; border-collapse: collapse; flex: 1; }}
  td {{ border: 1px solid #9e9e9e; padding: 10px 14px; vertical-align: middle; background: #ffffff; }}
  td.lbl {{ width: 150px; font-size: 14px; }}
  td img {{ width: 100%; max-height: 170px; object-fit: contain; object-position: left center; display: block; }}
  @media print {{ body {{ background: #fff; margin: 0; }} .slide {{ box-shadow: none; margin: 0; }} }}
</style>
</head>
<body>{''.join(slides_html)}</body>
</html>
"""
