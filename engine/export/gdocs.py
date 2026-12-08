"""Multi-tab Google Docs exporter via OAuth-authenticated gdocs CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models import PageSchemaResult, SiteAnalysisResult
from .markdown import build_page_recommendations, build_recommended_snippets, format_script_pretty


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


def get_oauth_setup_guide() -> Dict[str, Any]:
    """Return step-by-step Google Docs OAuth setup guidance for local & CLI usage."""
    return {
        "steps": [
            "Ensure the gdocs CLI is installed and available on PATH (or ~/.gemini/antigravity/bin/gdocs).",
            "Run `gdocs auth login` (or click 'Sign in to Google Docs' in the Studio Export modal) to complete OAuth.",
            "Verify authentication with `gdocs auth status`.",
            "Click 'Create Multi-Tab Google Doc' or run `python3 app.py --cli <url> --export-docs`.",
        ],
        "docs_url": "https://developers.google.com/docs/api/how-tos/tabs",
    }


def get_gdocs_status() -> Dict[str, Any]:
    """Check whether gdocs CLI is installed and authenticated."""
    gdocs_bin = resolve_gdocs_bin()
    if not gdocs_bin:
        return {
            "available": False,
            "authenticated": False,
            "bin_path": None,
            "status_text": "gdocs CLI not found on PATH",
            "setup_guide": get_oauth_setup_guide(),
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
            "setup_guide": get_oauth_setup_guide(),
        }
    except Exception as exc:
        return {
            "available": True,
            "authenticated": False,
            "bin_path": gdocs_bin,
            "status_text": str(exc),
            "setup_guide": get_oauth_setup_guide(),
        }


def _normalize_tab_title(raw_title: str, fallback: str) -> str:
    cleaned = " ".join((raw_title or "").split()).strip()
    if not cleaned:
        cleaned = fallback
    return cleaned[:95]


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

    index_table: List[List[str]] = [["Tab", "Detected Type", "Confidence", "Score", "Canonical URL"]]
    for idx, pg in enumerate(analysis.pages, start=1):
        ctype = pg.canonical_type or pg.page_type
        index_table.append([
            _normalize_tab_title(pg.tab_title, f"Page {idx}"),
            ctype,
            f"{round(pg.confidence * 100)}%",
            f"{pg.score}/100",
            pg.canonical_url,
        ])

    return [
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


def _unique_tab_title(raw_title: str, fallback: str, used_titles: set[str], suffix_num: int) -> str:
    tname = _normalize_tab_title(raw_title, fallback)
    if tname in used_titles:
        suffix = f" ({suffix_num})"
        tname = f"{tname[:95 - len(suffix)]}{suffix}"
    used_titles.add(tname)
    return tname


def _build_page_batch(page: PageSchemaResult) -> List[Dict[str, Any]]:
    ctype = page.canonical_type or page.page_type
    conf_pct = f"{round(page.confidence * 100)}%"
    meta_table = [
        ["Canonical Type", "Confidence", "Validation Score", "Schema.org @types", "@graph Topology"],
        [
            ctype,
            conf_pct,
            f"{page.score}/100",
            ", ".join(page.generated_types) or "—",
            f"{len(page.graph_nodes)} nodes · {len(page.graph_edges)} edges",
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
        {"op": "horizontal-rule"},
        {
            "op": "append",
            "text": format_script_pretty(page),
            "font_family": "Roboto Mono",
            "font_size": 9.5,
            "text_color": "#202124",
            "paragraph_bg_color": "#F8F9FA",
        },
    ])

    recs = build_page_recommendations(page)
    if recs:
        ops.append({
            "op": "heading",
            "text": "Important Recommendations",
            "level": "2",
            "font_size": 13,
            "text_color": "#1a73e8",
            "bold": True,
            "space_above": 12,
            "space_below": 4,
        })
        ops.append({"op": "bullet-list", "items": recs})

    addons = page.recommended_snippets or build_recommended_snippets(page)
    if addons:
        ops.append({
            "op": "heading",
            "text": "Suggested Schema Code Additions",
            "level": "2",
            "font_size": 12.5,
            "text_color": "#188038",
            "bold": True,
            "space_above": 10,
            "space_below": 4,
        })
        for sn in addons:
            ops.append({
                "op": "rich-text",
                "runs": [
                    {"text": f"{sn['title']}: ", "bold": True},
                    {"text": sn["why"], "text_color": "#5f6368"},
                ],
            })
            ops.append({
                "op": "append",
                "text": json.dumps(sn["jsonld"], indent=2, ensure_ascii=False),
                "font_family": "Roboto Mono",
                "font_size": 9.0,
                "text_color": "#202124",
                "paragraph_bg_color": "#F8F9FA",
            })

    return ops


def _write_tab_batch(gdocs_bin: str, doc_id: str, tab_id: str, batch_ops: List[Dict[str, Any]], tmp_path: str) -> None:
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(batch_ops, f, ensure_ascii=False)
    _run_gdocs([gdocs_bin, "mutate", "batch", doc_id, "--replace-all", "--auto-fit-tables", "--tab", tab_id, "-f", tmp_path])


def export_to_google_doc(
    analysis: SiteAnalysisResult,
    doc_title: str = "",
    *,
    include_definition_tab: bool = False,
) -> Dict[str, Any]:
    """Create a tab-focused multi-tab Google Doc via the gdocs CLI and return its URL and tab links."""
    gdocs_bin = resolve_gdocs_bin()
    if not gdocs_bin:
        raise FileNotFoundError("gdocs CLI is not installed on this host.")

    title = (doc_title or "").strip() or f"{analysis.profile.site_name or 'Website'} - Schema Optimization"
    doc_info = _run_gdocs([gdocs_bin, "mutate", "create", "--title", title, "--json"], capture_json=True)
    doc_id = doc_info["id"]

    tabs_out: List[Dict[str, str]] = []
    used_titles: set[str] = set()

    with tempfile.TemporaryDirectory() as tmpdir:
        if include_definition_tab or not analysis.pages:
            _run_gdocs([gdocs_bin, "mutate", "rename-tab", doc_id, "t.0", "Definition"])
            used_titles.add("Definition")
            _write_tab_batch(
                gdocs_bin,
                doc_id,
                "t.0",
                _build_definition_batch(analysis, title=title),
                os.path.join(tmpdir, "def.json"),
            )
            tabs_out.append({
                "title": "Definition",
                "tab_id": "t.0",
                "url": f"https://docs.google.com/document/d/{doc_id}/edit?tab=t.0",
            })
            remaining_pages = list(enumerate(analysis.pages, start=1))
        else:
            first_page = analysis.pages[0]
            first_title = _unique_tab_title(first_page.tab_title, "Home Page Schema", used_titles, 1)
            _run_gdocs([gdocs_bin, "mutate", "rename-tab", doc_id, "t.0", first_title])
            _write_tab_batch(
                gdocs_bin,
                doc_id,
                "t.0",
                _build_page_batch(first_page),
                os.path.join(tmpdir, "tab_0.json"),
            )
            tabs_out.append({
                "title": first_title,
                "tab_id": "t.0",
                "url": f"https://docs.google.com/document/d/{doc_id}/edit?tab=t.0",
            })
            remaining_pages = [(idx, pg) for idx, pg in enumerate(analysis.pages[1:], start=1)]

        for idx, page in remaining_pages:
            tname = _unique_tab_title(page.tab_title, f"Page {idx + 1}", used_titles, idx + 1)
            tab_info = _run_gdocs(
                [gdocs_bin, "mutate", "create-tab", doc_id, "--title", tname, "--index", str(idx), "--json"],
                capture_json=True,
            )
            tab_id = tab_info["tabId"]
            _write_tab_batch(
                gdocs_bin,
                doc_id,
                tab_id,
                _build_page_batch(page),
                os.path.join(tmpdir, f"tab_{idx}.json"),
            )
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
