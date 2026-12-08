"""Export generated schemas to Markdown decks, multi-tab HTML bundles, or live multi-tab Google Docs."""

import html
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import PageSchemaResult, SiteAnalysisResult


def resolve_gdocs_bin() -> Optional[str]:
    """Locate the gdocs CLI executable on PATH or standard Antigravity plugin paths."""
    found = shutil.which("gdocs")
    if found and os.access(found, os.X_OK):
        return found

    home = Path.home()
    candidates = [
        home / ".gemini" / "antigravity" / "bin" / "gdocs",
        home / ".gemini" / "antigravity" / "plugin_bin" / "gdocs" / "gdocs",
        home / ".gemini" / "config" / "plugins" / "gdocs" / "skills" / "gdocs" / "scripts" / "gdocs",
    ]
    for candidate in candidates:
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def get_gdocs_status() -> Dict[str, Any]:
    """Check whether gdocs CLI is installed and authenticated."""
    gdocs_bin = resolve_gdocs_bin()
    if not gdocs_bin:
        return {
            "available": False,
            "authenticated": False,
            "bin_path": None,
            "status_text": "gdocs CLI not found on PATH",
        }

    try:
        proc = subprocess.run(
            [gdocs_bin, "auth", "status"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        combined = f"{proc.stdout}\n{proc.stderr}".strip()
        lower = combined.lower()
        not_logged_in = "not logged in" in lower or "no credentials" in lower or "run 'gdocs auth login'" in lower
        authenticated = proc.returncode == 0 and not not_logged_in
        return {
            "available": True,
            "authenticated": authenticated,
            "bin_path": gdocs_bin,
            "status_text": combined or ("Authenticated" if authenticated else "Not logged in"),
        }
    except Exception as exc:
        return {
            "available": True,
            "authenticated": False,
            "bin_path": gdocs_bin,
            "status_text": str(exc),
        }


def _normalize_tab_title(raw_title: str, fallback: str) -> str:
    cleaned = " ".join((raw_title or "").split()).strip()
    if not cleaned:
        cleaned = fallback
    return cleaned[:95]


def _format_script_pretty(page: PageSchemaResult) -> str:
    """Ensure JSON-LD inside <script> is cleanly indented for readable monospace blocks."""
    raw = (page.script_html or "").strip()
    if page.schema_obj:
        pretty_json = json.dumps(page.schema_obj, indent=2, ensure_ascii=False)
        return f'<script type="application/ld+json">\n{pretty_json}\n</script>'
    return raw


def _run_gdocs(cmd: List[str], *, capture_json: bool = False) -> Any:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        lower = detail.lower()
        if "not logged in" in lower or "no credentials" in lower or "auth login" in lower:
            raise PermissionError(
                "gdocs CLI is not authenticated. Run 'gdocs auth login' (or click Sign in to Google Docs) and retry."
            ) from exc
        raise RuntimeError(f"gdocs command failed ({' '.join(cmd[:3])}): {detail}") from exc

    if capture_json:
        return json.loads(proc.stdout)
    return proc.stdout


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
        "| Tab | Page Type | Score | Generated @types | Canonical URL |",
        "|---|---|---:|---|---|",
    ]

    for page in analysis.pages:
        gtypes = ", ".join(page.generated_types) or "—"
        lines.append(f"| {page.tab_title} | `{page.page_type}` | {page.score}/100 | {gtypes} | {page.canonical_url} |")

    lines.extend(["", "---", ""])

    for page in analysis.pages:
        lines.append(f"## {page.tab_title}")
        lines.append("")
        lines.append(f"**URL:** {page.canonical_url}  ")
        lines.append(f"**Page Type:** `{page.page_type}` · **Score:** {page.score}/100 · **Generated Types:** {', '.join(page.generated_types) or '—'}")
        if page.redirected_from:
            lines.append("")
            lines.append(f"> Note: `{page.redirected_from}` redirects (301) to `{page.canonical_url}`.")
        lines.append("")
        lines.append("```html")
        lines.append(_format_script_pretty(page))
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
        f"<td><code>{esc(pg.page_type)}</code></td>"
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
        page_sections.append(
            f"<section class=\"tab-section\">"
            f"<h1>{esc(pg.tab_title)}</h1>"
            f"<p><strong>URL:</strong> <a href=\"{esc(pg.canonical_url)}\">{esc(pg.canonical_url)}</a></p>"
            f"{redirect_html}"
            f"<table>"
            f"<thead><tr><th>Page Type</th><th>Validation Score</th><th>@graph Nodes / Edges</th><th>Existing Types</th><th>Generated Types</th></tr></thead>"
            f"<tbody><tr>"
            f"<td><code>{esc(pg.page_type)}</code></td>"
            f"<td><strong>{pg.score}/100</strong></td>"
            f"<td>{len(pg.graph_nodes)} nodes / {len(pg.graph_edges)} edges</td>"
            f"<td>{esc(', '.join(pg.existing_types) or 'None detected')}</td>"
            f"<td>{esc(', '.join(pg.generated_types) or '—')}</td>"
            f"</tr></tbody>"
            f"</table>"
            + (f"<h2>Validation Summary</h2><ul>{checks_html}</ul>" if checks_html else "")
            + f"<h2>JSON-LD Implementation</h2>"
            f"<pre><code>{esc(_format_script_pretty(pg))}</code></pre>"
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
      <thead><tr><th>Tab</th><th>Page Type</th><th>Score</th><th>Generated @types</th><th>Canonical URL</th></tr></thead>
      <tbody>{index_rows}</tbody>
    </table>
  </section>
  {"".join(page_sections)}
</body>
</html>
"""


def _build_definition_batch(analysis: SiteAnalysisResult, title: str = "") -> List[Dict[str, Any]]:
    p = analysis.profile
    resolved_title = title.strip() or f"{p.site_name or 'Website'} - Schema Optimization"

    summary_table = [
        ["Site Name", "Entity Type", "Pages Audited", "Avg Score", "@graph Nodes", "Generated Types"],
        [
            p.site_name or "Website",
            p.entity_type or "LocalBusiness",
            str(len(analysis.pages)),
            f"{analysis.average_score}/100",
            str(analysis.total_nodes),
            str(analysis.total_generated_types),
        ],
    ]

    index_table: List[List[str]] = [["Tab", "Page Type", "Score", "Generated @types", "Canonical URL"]]
    for idx, pg in enumerate(analysis.pages, start=1):
        index_table.append([
            _normalize_tab_title(pg.tab_title, f"Page {idx}"),
            pg.page_type,
            f"{pg.score}/100",
            ", ".join(pg.generated_types) or "—",
            pg.canonical_url,
        ])

    ops: List[Dict[str, Any]] = [
        {"op": "set-default-style", "font_family": "Lato", "font_size": 11, "text_color": "#202124", "line_spacing": 115},
        {"op": "heading", "text": resolved_title, "level": "TITLE", "font_size": 24, "text_color": "#1a1a1a", "bold": True, "space_below": 6},
        {"op": "rich-text", "runs": [
            {"text": "URL: ", "bold": True},
            {"text": p.base_url, "url": p.base_url, "text_color": "#1155cc", "bold": False},
        ]},
        {"op": "insert-table", "table_data": summary_table, "table_header_bold": True},
        {"op": "style-table", "table_num": 1, "bg_color": "#eef2f6", "row": 0},
        {"op": "heading", "text": "Definition", "level": "1", "font_size": 18, "text_color": "#1a1a1a", "bold": True, "space_above": 12, "space_below": 6},
        {"op": "append", "text": "Schema (also called schema markup or structured data) is a type of code you add to your website to help search engines better understand your content."},
        {"op": "numbered-list", "text": "Enhances Search Visibility with Rich Snippets", "bold": True},
        {"op": "append", "text": "Schema helps your website appear with rich features in search results (such as star ratings, FAQs, and events), which grabs more attention and increases clicks."},
        {"op": "numbered-list", "text": "Improves Search Engine Understanding", "bold": True},
        {"op": "append", "text": "Structured data makes it easier for Google and other search engines to understand your website's content, purpose, and key details, which can improve your SEO performance."},
        {"op": "numbered-list", "text": "Boosts Click-Through Rate (CTR)", "bold": True},
        {"op": "append", "text": "By making your search listings more visually appealing and informative, schema increases the chances users will click on your website over others."},
        {"op": "heading", "text": "Page Tabs Index", "level": "2", "font_size": 14, "text_color": "#1a1a1a", "bold": True, "space_above": 14, "space_below": 6},
        {"op": "insert-table", "table_data": index_table, "table_header_bold": True},
        {"op": "style-table", "table_num": 2, "bg_color": "#eef2f6", "row": 0},
    ]
    return ops


def _build_page_batch(page: PageSchemaResult) -> List[Dict[str, Any]]:
    meta_table = [
        ["Page Type", "Validation Score", "@graph Topology", "Existing Types", "Generated Types"],
        [
            page.page_type,
            f"{page.score}/100",
            f"{len(page.graph_nodes)} nodes / {len(page.graph_edges)} edges",
            ", ".join(page.existing_types) or "None",
            ", ".join(page.generated_types) or "—",
        ],
    ]

    ops: List[Dict[str, Any]] = [
        {"op": "set-default-style", "font_family": "Lato", "font_size": 11, "text_color": "#202124", "line_spacing": 115},
        {"op": "heading", "text": page.tab_title or "Page Schema", "level": "1", "font_size": 22, "text_color": "#1a1a1a", "bold": True, "space_below": 6},
        {"op": "rich-text", "runs": [
            {"text": "URL: ", "bold": True},
            {"text": page.canonical_url, "url": page.canonical_url, "text_color": "#1155cc", "bold": False},
        ]},
    ]
    if page.redirected_from:
        ops.append({
            "op": "rich-text",
            "paragraph_bg_color": "#F1F3F4",
            "font_size": 10,
            "runs": [
                {"text": f"Note: {page.redirected_from} redirects (301) to the canonical URL {page.canonical_url}.", "italic": True, "text_color": "#3c4043"}
            ],
        })

    ops.extend([
        {"op": "insert-table", "table_data": meta_table, "table_header_bold": True},
        {"op": "style-table", "table_num": 1, "bg_color": "#eef2f6", "row": 0},
    ])

    if page.checks:
        ops.append({"op": "heading", "text": "Validation Summary", "level": "2", "font_size": 13, "text_color": "#1a1a1a", "bold": True, "space_above": 10, "space_below": 4})
        bullet_items = [
            f"[{'PASS' if chk.passed else 'CHECK'}] {chk.name}: {chk.message}"
            for chk in page.checks[:8]
        ]
        ops.append({"op": "bullet-list", "items": bullet_items})

    ops.extend([
        {"op": "heading", "text": "JSON-LD Implementation", "level": "2", "font_size": 13, "text_color": "#1a1a1a", "bold": True, "space_above": 12, "space_below": 4},
        {"op": "horizontal-rule"},
        {
            "op": "append",
            "text": _format_script_pretty(page),
            "font_family": "Roboto Mono",
            "font_size": 9.5,
            "text_color": "#202124",
            "paragraph_bg_color": "#F8F9FA",
        },
    ])
    return ops


def export_to_google_doc(analysis: SiteAnalysisResult, doc_title: str = "") -> Dict[str, Any]:
    """Create a multi-tab Google Doc via the gdocs CLI and return its URL and tab links."""
    gdocs_bin = resolve_gdocs_bin()
    if not gdocs_bin:
        raise FileNotFoundError("gdocs CLI is not installed on this host.")

    title = (doc_title or "").strip() or f"{analysis.profile.site_name or 'Website'} - Schema Optimization"
    doc_info = _run_gdocs([gdocs_bin, "mutate", "create", "--title", title, "--json"], capture_json=True)
    doc_id = doc_info["id"]

    # Rename default tab t.0 -> Definition
    _run_gdocs([gdocs_bin, "mutate", "rename-tab", doc_id, "t.0", "Definition"])

    with tempfile.TemporaryDirectory() as tmpdir:
        def_path = os.path.join(tmpdir, "def.json")
        with open(def_path, "w", encoding="utf-8") as f:
            json.dump(_build_definition_batch(analysis, title=title), f, ensure_ascii=False)
        _run_gdocs([gdocs_bin, "mutate", "batch", doc_id, "--replace-all", "--auto-fit-tables", "--tab", "t.0", "-f", def_path])

        tabs_out: List[Dict[str, str]] = [
            {"title": "Definition", "tab_id": "t.0", "url": f"https://docs.google.com/document/d/{doc_id}/edit?tab=t.0"}
        ]
        used_titles = {"Definition"}
        for idx, page in enumerate(analysis.pages, start=1):
            tname = _normalize_tab_title(page.tab_title, f"Page {idx}")
            if tname in used_titles:
                suffix = f" ({idx})"
                tname = f"{tname[:95 - len(suffix)]}{suffix}"
            used_titles.add(tname)

            tab_info = _run_gdocs(
                [gdocs_bin, "mutate", "create-tab", doc_id, "--title", tname, "--index", str(idx), "--json"],
                capture_json=True,
            )
            tab_id = tab_info["tabId"]
            bpath = os.path.join(tmpdir, f"tab_{idx}.json")
            with open(bpath, "w", encoding="utf-8") as f:
                json.dump(_build_page_batch(page), f, ensure_ascii=False)
            _run_gdocs([gdocs_bin, "mutate", "batch", doc_id, "--replace-all", "--auto-fit-tables", "--tab", tab_id, "-f", bpath])
            tabs_out.append({
                "title": tname,
                "tab_id": tab_id,
                "url": f"https://docs.google.com/document/d/{doc_id}/edit?tab={tab_id}",
            })

    return {
        "doc_id": doc_id,
        "title": title,
        "url": f"https://docs.google.com/document/d/{doc_id}/edit",
        "tabs": tabs_out,
    }
