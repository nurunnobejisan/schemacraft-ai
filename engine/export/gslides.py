"""Before/After Schema Optimization Google Slides exporter via OAuth-authenticated gslides CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..models import SiteAnalysisResult
from .cards import (
    render_rich_results_card_png,
    render_schema_validator_card_png,
    summarize_before_after,
)


def resolve_gslides_bin() -> Optional[str]:
    """Locate the gslides CLI executable on PATH or Antigravity plugin paths."""
    found = shutil.which("gslides")
    if found and os.access(found, os.X_OK):
        return found

    home = Path.home()
    candidates = [
        home / ".gemini" / "antigravity" / "bin" / "gslides",
        home / ".gemini" / "antigravity" / "plugin_bin" / "gslides" / "gslides",
        home / ".gemini" / "config" / "plugins" / "gslides" / "skills" / "gslides" / "scripts" / "gslides",
    ]
    for candidate in candidates:
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def get_gslides_status() -> Dict[str, Any]:
    """Check whether gslides CLI is installed and authenticated."""
    gslides_bin = resolve_gslides_bin()
    if not gslides_bin:
        return {
            "available": False,
            "authenticated": False,
            "bin_path": None,
            "status_text": "gslides CLI not found on PATH",
        }
    try:
        proc = subprocess.run([gslides_bin, "auth", "status"], capture_output=True, text=True, timeout=4, check=False)
        combined = f"{proc.stdout}\n{proc.stderr}".strip()
        lower = combined.lower()
        not_logged = "not logged in" in lower or "no credentials" in lower or "run 'gslides auth login'" in lower
        authenticated = proc.returncode == 0 and not not_logged
        return {
            "available": True,
            "authenticated": authenticated,
            "bin_path": gslides_bin,
            "status_text": combined or ("Authenticated" if authenticated else "Not logged in"),
        }
    except Exception as exc:
        return {
            "available": True,
            "authenticated": False,
            "bin_path": gslides_bin,
            "status_text": str(exc),
        }


def _run_gslides(cmd: List[str], *, capture_json: bool = False) -> Any:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        lower = detail.lower()
        if "not logged in" in lower or "no credentials" in lower or "auth login" in lower:
            raise PermissionError(
                "gslides CLI is not authenticated. Run 'gslides auth login' (or click Sign in to Google Slides) and retry."
            ) from exc
        raise RuntimeError(f"gslides command failed ({' '.join(cmd[:3])}): {detail}") from exc

    if capture_json:
        return json.loads(proc.stdout)
    return proc.stdout


def export_to_google_slides(
    analysis: SiteAnalysisResult,
    doc_title: str = "",
    *,
    doc_url: str = "",
    doc_tabs: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """Create a multi-slide Before/After Schema Optimization presentation in Google Slides."""
    gslides_bin = resolve_gslides_bin()
    if not gslides_bin:
        raise FileNotFoundError("gslides CLI is not installed on this host.")

    site_name = analysis.profile.site_name or "Website"
    title = (doc_title or "").strip() or f"{site_name} - Schema Optimization PPT"

    created = _run_gslides([gslides_bin, "mutate", "create", "--title", title, "--json"], capture_json=True)
    pres_id = created["id"]
    slides_info = _run_gslides([gslides_bin, "readonly", "list-slides", pres_id, "--json"], capture_json=True)
    cover_slide_id = slides_info[0]["objectId"] if isinstance(slides_info, list) and slides_info else ""

    slide_entries: List[Dict[str, str]] = []
    if cover_slide_id:
        _run_gslides([gslides_bin, "mutate", "set-background", pres_id, "--slide", cover_slide_id, "--color", "#462B7A"])
        _run_gslides([
            gslides_bin, "mutate", "add-textbox", pres_id,
            "--slide", cover_slide_id,
            "--text", f"{site_name}\nSchema Markup Optimization · Schema.org V30.1 + Rich Results",
            "--x", "48", "--y", "130", "--width", "580", "--height", "150",
        ])
        slide_entries.append({"title": f"{site_name} (Cover)", "slide_id": cover_slide_id})

    # Slide 2: Definition
    def_res = _run_gslides([gslides_bin, "mutate", "add-slide", pres_id, "--json"], capture_json=True)
    def_id = def_res["slideId"]
    _run_gslides([
        gslides_bin, "mutate", "add-textbox", pres_id,
        "--slide", def_id,
        "--text", (
            "Definition\n\n"
            f"Schema markup structures {site_name}'s pages for search engines & AI assistants:\n"
            "• Rich Results eligibility in Google Search\n"
            "• Strong local SEO & Knowledge Panel entity linking\n"
            "• Zero-fabrication V30.1 compliance across all page tabs"
        ),
        "--x", "42", "--y", "36", "--width", "630", "--height", "320",
    ])
    slide_entries.append({"title": "Definition", "slide_id": def_id})

    tab_by_title = {t["title"].lower(): t["url"] for t in (doc_tabs or []) if t.get("title") and t.get("url")}

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, page in enumerate(analysis.pages):
            summary = summarize_before_after(page)
            base_name = summary["slide_base_name"]
            after_link = tab_by_title.get((page.tab_title or "").lower()) or doc_url or page.canonical_url

            b_rrt = render_rich_results_card_png(summary["before_audit"], tmp / f"s{idx}_br.png")
            b_val = render_schema_validator_card_png(
                summary["before_payload"],
                page.canonical_url,
                tmp / f"s{idx}_bv.png",
                errors=int(summary["before_audit"].get("error_count", 0)),
                warnings=int(summary["before_audit"].get("warning_count", 0)),
            )

            a_err = sum(1 for c in page.checks if not c.passed and c.severity == "error")
            a_warn = sum(1 for c in page.checks if not c.passed and c.severity != "error")
            a_rrt = render_rich_results_card_png(summary["after_audit"], tmp / f"s{idx}_ar.png")
            a_val = render_schema_validator_card_png(
                page.schema_obj,
                page.canonical_url,
                tmp / f"s{idx}_av.png",
                errors=a_err,
                warnings=a_warn,
            )

            for phase, body_txt, href, rrt_png, val_png in [
                ("Before", summary["before_summary"], page.canonical_url, b_rrt, b_val),
                ("After", summary["after_summary"], after_link, a_rrt, a_val),
            ]:
                s_res = _run_gslides([gslides_bin, "mutate", "add-slide", pres_id, "--json"], capture_json=True)
                sid = s_res["slideId"]
                stitle = f"{base_name} ({phase})"
                _run_gslides([
                    gslides_bin, "mutate", "add-textbox", pres_id,
                    "--slide", sid,
                    "--text", f"{stitle}\n{body_txt} ({href})",
                    "--x", "28", "--y", "16", "--width", "660", "--height", "72",
                ])
                _run_gslides([
                    gslides_bin, "mutate", "add-textbox", pres_id,
                    "--slide", sid,
                    "--text", f"Rich Search Result\n{summary['rrt_url']}\n\n\nSchema.org\n{summary['validator_url']}",
                    "--x", "28", "--y", "118", "--width", "120", "--height", "240",
                ])
                _run_gslides([
                    gslides_bin, "mutate", "insert-image-from-file", pres_id,
                    "--slide", sid, "--file", str(rrt_png), "--x", "158", "--y", "105", "--width", "530", "--height", "125",
                ])
                _run_gslides([
                    gslides_bin, "mutate", "insert-image-from-file", pres_id,
                    "--slide", sid, "--file", str(val_png), "--x", "158", "--y", "242", "--width", "530", "--height", "130",
                ])
                slide_entries.append({"title": stitle, "slide_id": sid})

    # Final slide: Questions?
    end_res = _run_gslides([gslides_bin, "mutate", "add-slide", pres_id, "--json"], capture_json=True)
    end_id = end_res["slideId"]
    _run_gslides([gslides_bin, "mutate", "set-background", pres_id, "--slide", end_id, "--color", "#462B7A"])
    _run_gslides([
        gslides_bin, "mutate", "add-textbox", pres_id,
        "--slide", end_id,
        "--text", f"Questions?\n{site_name} · {len(analysis.pages)} Pages Audited · {analysis.average_score}/100 Avg Score",
        "--x", "60", "--y", "150", "--width", "600", "--height", "120",
    ])
    slide_entries.append({"title": "Questions?", "slide_id": end_id})

    return {
        "presentation_id": pres_id,
        "title": title,
        "url": f"https://docs.google.com/presentation/d/{pres_id}/edit",
        "slides": slide_entries,
    }
