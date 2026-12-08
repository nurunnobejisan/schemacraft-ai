"""Markdown deck and Google-Docs-importable multi-tab HTML exporters."""

from __future__ import annotations

import html
import json
from typing import List

from ..models import PageSchemaResult, SiteAnalysisResult


def format_script_pretty(page: PageSchemaResult) -> str:
    """Ensure JSON-LD inside <script> is cleanly indented for readable monospace blocks."""
    raw = (page.script_html or "").strip()
    if page.schema_obj:
        pretty_json = json.dumps(page.schema_obj, indent=2, ensure_ascii=False)
        return f'<script type="application/ld+json">\n{pretty_json}\n</script>'
    return raw


def render_markdown_deck(analysis: SiteAnalysisResult) -> str:
    """Render the full Schema Optimization deck in Markdown matching the Google Doc layout."""
    p = analysis.profile
    lines: List[str] = [
        f"# {p.site_name or 'Website'} - Schema Optimization",
        "",
        f"**URL:** {p.base_url}  ",
        f"**Entity Type:** {p.entity_type} · **Pages:** {len(analysis.pages)} · **Avg Score:** {analysis.average_score}/100 · **@graph Nodes:** {analysis.total_nodes}",
        "",
        "## Definition",
        "",
        "Schema (also called schema markup or structured data) is a type of code you add to your website to help search engines better understand your content.",
        "",
        "1. **Enhances Search Visibility with Rich Snippets** — Schema helps your website appear with rich features in search results (such as star ratings, FAQs, and events), which grabs more attention and increases clicks.",
        "2. **Improves Search Engine Understanding** — Structured data makes it easier for Google and other search engines to understand your website's content, purpose, and key details, which can improve your SEO performance.",
        "3. **Boosts Click-Through Rate (CTR)** — By making your search listings more visually appealing and informative, schema increases the chances users will click on your website over others.",
        "",
        "### Page Tabs Overview",
        "",
        "| Tab | Detected Type | Confidence | Score | Generated @types | Canonical URL |",
        "|---|---|---:|---:|---|---|",
    ]

    for page in analysis.pages:
        gtypes = ", ".join(page.generated_types) or "—"
        ctype = page.canonical_type or page.page_type
        conf_pct = f"{round(page.confidence * 100)}%"
        lines.append(f"| {page.tab_title} | `{ctype}` | {conf_pct} | {page.score}/100 | {gtypes} | {page.canonical_url} |")

    lines.extend(["", "---", ""])

    for page in analysis.pages:
        ctype = page.canonical_type or page.page_type
        conf_pct = f"{round(page.confidence * 100)}%"
        lines.append(f"## {page.tab_title}")
        lines.append("")
        lines.append(f"**URL:** {page.canonical_url}  ")
        lines.append(f"**Detected Type:** `{ctype}` ({conf_pct} confidence) · **Score:** {page.score}/100 · **Generated Types:** {', '.join(page.generated_types) or '—'}")
        if page.redirected_from:
            lines.append("")
            lines.append(f"> Note: `{page.redirected_from}` redirects (301) to `{page.canonical_url}`.")
        if page.needs_input:
            lines.append("")
            lines.append("**Needs Input (Missing Fields):** " + ", ".join(f"`{m.schema_type}.{m.field}`" for m in page.needs_input))
        lines.append("")
        lines.append("```html")
        lines.append(format_script_pretty(page))
        lines.append("```")
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


def render_multitab_html(analysis: SiteAnalysisResult, doc_title: str = "") -> str:
    """Render a Google-Docs-importable multi-section HTML pack with clean typography and tables."""
    p = analysis.profile
    title = doc_title.strip() or f"{p.site_name or 'Website'} - Schema Optimization"
    esc = html.escape

    index_rows = "".join(
        f"<tr>"
        f"<td><strong>{esc(pg.tab_title)}</strong></td>"
        f"<td><code>{esc(pg.canonical_type or pg.page_type)}</code> ({round(pg.confidence * 100)}%)</td>"
        f"<td>{pg.score}/100</td>"
        f"<td>{esc(', '.join(pg.generated_types) or '—')}</td>"
        f"<td><a href=\"{esc(pg.canonical_url)}\">{esc(pg.canonical_url)}</a></td>"
        f"</tr>"
        for pg in analysis.pages
    )

    page_sections: List[str] = []
    for pg in analysis.pages:
        redirect_html = (
            f"<p class=\"callout\"><em>Note: {esc(pg.redirected_from)} redirects (301) to {esc(pg.canonical_url)}.</em></p>"
            if pg.redirected_from
            else ""
        )
        checks_html = "".join(
            f"<li><strong>{'PASS' if c.passed else 'CHECK'}</strong> — {esc(c.name)}: {esc(c.message)}</li>"
            for c in pg.checks[:8]
        )
        missing_html = (
            "<p><strong>Missing Fields (Needs Input):</strong> "
            + ", ".join(f"<code>{esc(m.schema_type)}.{esc(m.field)}</code>" for m in pg.needs_input)
            + "</p>"
            if pg.needs_input
            else ""
        )
        page_sections.append(
            f"<section class=\"tab-section\">"
            f"<h1>{esc(pg.tab_title)}</h1>"
            f"<p><strong>URL:</strong> <a href=\"{esc(pg.canonical_url)}\">{esc(pg.canonical_url)}</a></p>"
            f"{redirect_html}"
            f"<table>"
            f"<thead><tr><th>Detected Type</th><th>Confidence</th><th>Validation Score</th><th>@graph Nodes / Edges</th><th>Generated Types</th></tr></thead>"
            f"<tbody><tr>"
            f"<td><code>{esc(pg.canonical_type or pg.page_type)}</code></td>"
            f"<td>{round(pg.confidence * 100)}%</td>"
            f"<td><strong>{pg.score}/100</strong></td>"
            f"<td>{len(pg.graph_nodes)} nodes / {len(pg.graph_edges)} edges</td>"
            f"<td>{esc(', '.join(pg.generated_types) or '—')}</td>"
            f"</tr></tbody>"
            f"</table>"
            + missing_html
            + (f"<h2>Validation Summary</h2><ul>{checks_html}</ul>" if checks_html else "")
            + f"<h2>JSON-LD Implementation</h2>"
            f"<pre><code>{esc(format_script_pretty(pg))}</code></pre>"
            f"</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>{esc(title)}</title>
<style>
  body {{ font-family: Lato, Arial, sans-serif; color: #202124; max-width: 900px; margin: 36px auto; padding: 0 24px; line-height: 1.5; }}
  h1 {{ color: #1a1a1a; font-size: 24px; border-bottom: 1px solid #dadce0; padding-bottom: 6px; }}
  h2 {{ color: #1a1a1a; font-size: 17px; margin-top: 20px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13px; }}
  th, td {{ border: 1px solid #dadce0; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #eef2f6; font-weight: 700; }}
  pre {{ background: #f8f9fa; border: 1px solid #dadce0; border-radius: 6px; padding: 14px; font-family: 'Roboto Mono', monospace; font-size: 12px; overflow-x: auto; white-space: pre-wrap; }}
  .callout {{ background: #f1f3f4; padding: 10px 12px; border-left: 3px solid #3b556e; font-size: 13px; }}
  .tab-section {{ page-break-before: always; margin-top: 36px; }}
</style>
</head>
<body>
  <section>
    <h1>{esc(title)}</h1>
    <p><strong>URL:</strong> <a href="{esc(p.base_url)}">{esc(p.base_url)}</a></p>
    <table>
      <thead><tr><th>Site Name</th><th>Entity Type</th><th>Pages Audited</th><th>Average Score</th><th>@graph Nodes</th><th>Generated Types</th></tr></thead>
      <tbody><tr>
        <td>{esc(p.site_name or 'Website')}</td>
        <td>{esc(p.entity_type)}</td>
        <td>{len(analysis.pages)}</td>
        <td><strong>{analysis.average_score}/100</strong></td>
        <td>{analysis.total_nodes}</td>
        <td>{analysis.total_generated_types}</td>
      </tr></tbody>
    </table>
    <h2>Definition</h2>
    <p>Schema (also called schema markup or structured data) is a type of code you add to your website to help search engines better understand your content.</p>
    <ol>
      <li><strong>Enhances Search Visibility with Rich Snippets</strong> — Schema helps your website appear with rich features in search results (such as star ratings, FAQs, and events), which grabs more attention and increases clicks.</li>
      <li><strong>Improves Search Engine Understanding</strong> — Structured data makes it easier for Google and other search engines to understand your website's content, purpose, and key details, which can improve your SEO performance.</li>
      <li><strong>Boosts Click-Through Rate (CTR)</strong> — By making your search listings more visually appealing and informative, schema increases the chances users will click on your website over others.</li>
    </ol>
    <h2>Tab Index</h2>
    <table>
      <thead><tr><th>Tab</th><th>Detected Type</th><th>Score</th><th>Generated @types</th><th>Canonical URL</th></tr></thead>
      <tbody>{index_rows}</tbody>
    </table>
  </section>
  {"".join(page_sections)}
</body>
</html>
"""
