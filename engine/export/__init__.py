"""Unified exporter package for JSON-LD, CSV audit, Markdown, HTML, PPTX, Google Docs, and Google Slides."""

from .cards import summarize_before_after
from .csv_audit import export_csv_audit, render_csv_audit
from .gdocs import (
    _build_definition_batch,
    _build_page_batch,
    export_to_google_doc,
    get_gdocs_status,
    get_oauth_setup_guide,
    resolve_gdocs_bin,
)
from .gslides import export_to_google_slides, get_gslides_status, resolve_gslides_bin
from .jsonld import export_json_bundle, render_paste_snippet
from .markdown import (
    build_page_recommendations,
    build_recommended_snippets,
    format_script_pretty,
    render_markdown_deck,
    render_multitab_html,
)
from .pptx_deck import export_before_after_pptx, render_before_after_ppt_html

__all__ = [
    "_build_definition_batch",
    "_build_page_batch",
    "build_page_recommendations",
    "build_recommended_snippets",
    "export_before_after_pptx",
    "export_csv_audit",
    "export_json_bundle",
    "export_to_google_doc",
    "export_to_google_slides",
    "format_script_pretty",
    "get_gdocs_status",
    "get_gslides_status",
    "get_oauth_setup_guide",
    "render_before_after_ppt_html",
    "render_csv_audit",
    "render_markdown_deck",
    "render_multitab_html",
    "render_paste_snippet",
    "resolve_gdocs_bin",
    "resolve_gslides_bin",
    "summarize_before_after",
]
