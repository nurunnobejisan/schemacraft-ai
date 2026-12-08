"""Export generated schemas to Markdown decks, JSON bundles, or live multi-tab Google Docs."""

import json
import os
import subprocess
import tempfile
from typing import Any, Dict, List

from .models import SiteAnalysisResult


def render_markdown_deck(analysis: SiteAnalysisResult) -> str:
    """Render the full Schema Optimization deck in Markdown matching the Google Doc layout."""
    p = analysis.profile
    lines: List[str] = [
        f"# {p.site_name} - Schema Optimization",
        "",
        f"**URL:** {p.base_url}",
        "",
        "## Definition",
        "",
        "Schema (also called schema markup or structured data) is a type of code you add to your website to help search engines better understand your content.",
        "",
        "1. **Enhances Search Visibility with Rich Snippets** — Schema helps your website appear with rich features in search results (such as star ratings, FAQs, and events), which grabs more attention and increases clicks.",
        "2. **Improves Search Engine Understanding** — Structured data makes it easier for Google and other search engines to understand your website's content, purpose, and key details, which can improve your SEO performance.",
        "3. **Boosts Click-Through Rate (CTR)** — By making your search listings more visually appealing and informative, schema increases the chances users will click on your website over others.",
        "",
        "---",
        "",
    ]

    for page in analysis.pages:
        lines.append(f"## {page.tab_title}")
        lines.append("")
        lines.append(f"**URL:** {page.canonical_url}")
        if page.redirected_from:
            lines.append(f"> Note: `{page.redirected_from}` redirects to `{page.canonical_url}`.")
        lines.append("")
        lines.append("```html")
        lines.append(page.script_html)
        lines.append("```")
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


def _build_definition_batch(analysis: SiteAnalysisResult) -> List[Dict[str, Any]]:
    p = analysis.profile
    title = f"{p.site_name or 'Website'} - Schema Optimization"
    return [
        {"op": "set-default-style", "font_family": "Lato", "font_size": 11, "text_color": "#202124", "line_spacing": 115},
        {"op": "heading", "text": title, "level": "TITLE", "font_size": 24, "text_color": "#1a1a1a", "bold": True, "space_below": 8},
        {"op": "rich-text", "runs": [
            {"text": "URL: ", "bold": True},
            {"text": p.base_url, "url": p.base_url, "text_color": "#1155cc", "bold": False},
        ]},
        {"op": "heading", "text": "Definition", "level": "1", "font_size": 18, "text_color": "#1a1a1a", "bold": True, "space_above": 12, "space_below": 6},
        {"op": "append", "text": "Schema (also called schema markup or structured data) is a type of code you add to your website to help search engines better understand your content."},
        {"op": "numbered-list", "text": "Enhances Search Visibility with Rich Snippets", "bold": True},
        {"op": "append", "text": "Schema helps your website appear with rich features in search results (such as star ratings, FAQs, and events), which grabs more attention and increases clicks."},
        {"op": "numbered-list", "text": "Improves Search Engine Understanding", "bold": True},
        {"op": "append", "text": "Structured data makes it easier for Google and other search engines to understand your website's content, purpose, and key details, which can improve your SEO performance."},
        {"op": "numbered-list", "text": "Boosts Click-Through Rate (CTR)", "bold": True},
        {"op": "append", "text": "By making your search listings more visually appealing and informative, schema increases the chances users will click on your website over others."},
    ]


def _build_page_batch(page: Any) -> List[Dict[str, Any]]:
    ops: List[Dict[str, Any]] = [
        {"op": "set-default-style", "font_family": "Lato", "font_size": 11, "text_color": "#202124", "line_spacing": 115},
        {"op": "heading", "text": page.tab_title, "level": "1", "font_size": 24, "text_color": "#1a1a1a", "bold": True, "space_below": 6},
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
    ops.append({"op": "horizontal-rule"})
    ops.append({
        "op": "append",
        "text": page.script_html,
        "font_family": "Roboto Mono",
        "font_size": 9.5,
        "text_color": "#202124",
    })
    return ops


def export_to_google_doc(analysis: SiteAnalysisResult, doc_title: str = "") -> Dict[str, Any]:
    """Create a multi-tab Google Doc via the gdocs CLI and return its URL and tab links."""
    title = doc_title or f"{analysis.profile.site_name or 'Website'} - Schema Optimization"
    created = subprocess.check_output(["gdocs", "mutate", "create", "--title", title, "--json"], text=True)
    doc_info = json.loads(created)
    doc_id = doc_info["id"]

    # Rename default tab t.0 -> Definition
    subprocess.check_call(["gdocs", "mutate", "rename-tab", doc_id, "t.0", "Definition"])

    with tempfile.TemporaryDirectory() as tmpdir:
        def_path = os.path.join(tmpdir, "def.json")
        with open(def_path, "w", encoding="utf-8") as f:
            json.dump(_build_definition_batch(analysis), f, ensure_ascii=False)
        subprocess.check_call(["gdocs", "mutate", "batch", doc_id, "--replace-all", "--tab", "t.0", "-f", def_path])

        tabs_out: List[Dict[str, str]] = [
            {"title": "Definition", "tab_id": "t.0", "url": f"https://docs.google.com/document/d/{doc_id}/edit?tab=t.0"}
        ]
        used_titles = {"Definition"}
        for idx, page in enumerate(analysis.pages, start=1):
            tname = page.tab_title
            if tname in used_titles:
                tname = f"{tname} ({idx})"
            used_titles.add(tname)

            tab_raw = subprocess.check_output(
                ["gdocs", "mutate", "create-tab", doc_id, "--title", tname, "--index", str(idx), "--json"],
                text=True,
            )
            tab_id = json.loads(tab_raw)["tabId"]
            bpath = os.path.join(tmpdir, f"tab_{idx}.json")
            with open(bpath, "w", encoding="utf-8") as f:
                json.dump(_build_page_batch(page), f, ensure_ascii=False)
            subprocess.check_call(["gdocs", "mutate", "batch", doc_id, "--replace-all", "--tab", tab_id, "-f", bpath])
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
